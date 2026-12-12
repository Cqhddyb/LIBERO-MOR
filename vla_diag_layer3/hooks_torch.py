"""Unified 4-tier white-box probe harness & episode-disjoint probe cache for 5090-12~15 / H20-2~3.

Lazy-imports ``torch`` so pure-NumPy offline analytics and unit tests run anywhere while
full GPU probes execute natively across all 12 heterogeneous VLA adapters (aligned with
``eval-v2-execution-plan.md`` Sec. 7 & ``LAYER3_ATTRIBUTION_SPEC.md`` Sec. 5.1):

1. **In-Process PyTorch** (``OpenVLA-OFT``, ``UniVLA``, ``CogACT-Libero``, ``MolmoAct2-LIBERO``,
   ``SmolVLA``, PyTorch ``pi0.5``): ``adapter.get_probe_modules() -> {"C1", "C2", "C3"}`` +
   in-process ``CutpointHookManager`` & ``GaugeInjectionHook``.
2. **Isolated Worker / RPC** (``AVA-VLA``, ``TBD-VLA``, ``GR00T-N1.7-LIBERO``, ``RoVLA``):
   RPC ``set_probe_config(cutpoints, gauge_spec)`` using serializable ``serialize_gauge_spec``
   so pooled ``C1/C2/C3`` arrays return in ``last_diagnostics["probe_features"]`` and
   ``W_gauge`` executes inside the worker forward pass.
3. **Compiled / CUDA Graph** (``INTACT-zero`` ``junhanpro`` @ ``6bed47a``): toggles
   ``probe_mode=True`` (eager mode) exposing ``{"C1": encoder, "C2": predictor, "C3": intent_head_in}``
   and restores ``probe_mode=False`` on exit.
4. **JAX / Flax Native** (``pi0-fast``, JAX ``pi0.5``): ``get_probe_modules() -> None`` +
   functional ``predict_with_probes(obs, lang, state, cutpoints=("C1","C2","C3"), gauge_fn=None)``.
"""

from __future__ import annotations

import inspect
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

import numpy as np

from .probes_ridge_gauge import FrozenRidgeModel, LinearGaugeMap


CANONICAL_CUTPOINTS: tuple[str, str, str] = (
    "C1_vision_encoder",
    "C2_vlm_fusion",
    "C3_action_head_in",
)

CUTPOINT_ALIASES: dict[str, str] = {
    "C1": "C1_vision_encoder",
    "C2": "C2_vlm_fusion",
    "C3": "C3_action_head_in",
    "C1_vision_encoder": "C1_vision_encoder",
    "C2_vlm_fusion": "C2_vlm_fusion",
    "C3_action_head_in": "C3_action_head_in",
}

CUTPOINT_SHORTHAND: dict[str, str] = {
    "C1_vision_encoder": "C1",
    "C2_vlm_fusion": "C2",
    "C3_action_head_in": "C3",
    "C1": "C1",
    "C2": "C2",
    "C3": "C3",
}


def normalize_cutpoint_name(name: str) -> str:
    return CUTPOINT_ALIASES.get(str(name), str(name))


def cutpoint_to_shorthand(name: str) -> str:
    return CUTPOINT_SHORTHAND.get(str(name), str(name))


# Fallback dotted-attribute candidates per canonical cutpoint across the 12 VLA families.
DEFAULT_MODULE_CANDIDATES: dict[str, tuple[str, ...]] = {
    "C1_vision_encoder": (
        "vision_backbone",
        "model.vision_backbone",
        "vlm.vision_tower",
        "paligemma_with_expert.paligemma.model.multi_modal_projector",
        "paligemma_with_expert.paligemma.model.vision_tower",
        "paligemma_with_expert.paligemma.vision_tower",
        "model.vlm_with_expert.vlm.model.vision_model",
        "vision_encoder",
        "encoder",
        "backbone.vision_model",
    ),
    "C2_vlm_fusion": (
        "language_model.model.norm",
        "model.language_model.model.norm",
        "paligemma_with_expert.paligemma.model.language_model.norm",
        "paligemma_with_expert.paligemma.language_model.model.norm",
        "model.vlm_with_expert.vlm.model.text_model.norm",
        "vlm.language_model.model.norm",
        "backbone.language_model",
        "predictor",
        "world_model.predictor",
    ),
    "C3_action_head_in": (
        "intent_head_in",
        "action_head",
        "model.action_head",
        "paligemma_with_expert.gemma_expert.model.norm",
        "model.vlm_with_expert.lm_expert.norm",
        "action_expert",
        "action_operator",
        "actor",
        "policy_head",
    ),
}


def _require_torch() -> Any:
    try:
        import torch  # type: ignore
        return torch
    except ImportError as exc:
        raise RuntimeError(
            "PyTorch is required for live model hooks; run this module on 5090-12~15 GPU nodes."
        ) from exc


def _resolve_dotted_attr(root: Any, dotted: str) -> Any | None:
    cur = root
    for part in dotted.split("."):
        if cur is None or not hasattr(cur, part):
            return None
        cur = getattr(cur, part)
    return cur


def _unwrap_model_root(adapter: Any) -> Any:
    """Peel LIBERO-MOR Policy / Adapter wrappers down to the underlying nn.Module if present."""
    for attr in ("adapter", "backend", "policy", "model", "vla", "net"):
        child = getattr(adapter, attr, None)
        if child is not None:
            return child
    return adapter


def resolve_probe_modules(adapter: Any) -> dict[str, Any]:
    """Resolve ``{C1_vision_encoder, C2_vlm_fusion, C3_action_head_in}`` nn.Modules.

    1. Calls ``adapter.get_probe_modules()`` (or on ``adapter.adapter`` / ``adapter.backend``)
       if implemented, mapping shorthand keys ``C1/C2/C3`` to canonical names.
       If an adapter explicitly returns ``None`` or sets ``supports_torch_hooks = False``
       (e.g., JAX/Flax ``pi0-fast``), returns ``{}`` immediately without fallback traversal.
    2. Falls back to ``DEFAULT_MODULE_CANDIDATES`` dotted attribute traversal.
    """
    for obj in (adapter, getattr(adapter, "adapter", None), getattr(adapter, "backend", None)):
        if obj is None:
            continue
        if getattr(obj, "supports_torch_hooks", True) is False:
            return {}
        getter = getattr(obj, "get_probe_modules", None)
        if callable(getter):
            raw = getter()
            if raw is None:
                return {}
            resolved = {}
            for k, mod in raw.items():
                canon = normalize_cutpoint_name(str(k))
                if mod is not None:
                    resolved[canon] = mod
            if resolved:
                return resolved

    root = _unwrap_model_root(adapter)
    resolved: dict[str, Any] = {}
    for canon, paths in DEFAULT_MODULE_CANDIDATES.items():
        for p in paths:
            mod = _resolve_dotted_attr(root, p)
            if mod is not None and hasattr(mod, "register_forward_hook"):
                resolved[canon] = mod
                break
    return resolved


# ---------------------------------------------------------------------------
# Pure-NumPy Attention Diagnostics (usable offline or from AttentionHijackHook)
# ---------------------------------------------------------------------------


def compute_attention_diagnostics(
    attn_weights: np.ndarray,
    *,
    true_instr_mask: np.ndarray | None = None,
    distractor_mask: np.ndarray | None = None,
    occlusion_patch_mask: np.ndarray | None = None,
    agentview_token_mask: np.ndarray | None = None,
    wrist_token_mask: np.ndarray | None = None,
    eps: float = 1e-12,
) -> dict[str, float | None]:
    """Compute Stage 3D Pillar 5 attention metrics from attention weights ``(..., Q, K)``."""
    w = np.asarray(attn_weights, dtype=np.float64)
    if w.ndim < 2:
        raise ValueError(f"Expected attention tensor with >= 2 dims (..., Q, K), got {w.shape}")
    # Average over batch, heads, and query positions -> key-level attention distribution (K,).
    key_mass = np.mean(w, axis=tuple(range(w.ndim - 1)))

    distractor_hijack: float | None = None
    if true_instr_mask is not None and distractor_mask is not None:
        tm = np.asarray(true_instr_mask, dtype=bool).reshape(-1)
        dm = np.asarray(distractor_mask, dtype=bool).reshape(-1)
        true_m = float(np.sum(key_mass[tm]))
        dist_m = float(np.sum(key_mass[dm]))
        distractor_hijack = float(dist_m / max(true_m + dist_m, eps))

    occl_leakage: float | None = None
    if occlusion_patch_mask is not None:
        om = np.asarray(occlusion_patch_mask, dtype=bool).reshape(-1)
        vis_total = (
            float(np.sum(key_mass[np.asarray(agentview_token_mask, dtype=bool).reshape(-1)]))
            if agentview_token_mask is not None
            else float(np.sum(key_mass))
        )
        occl_leakage = float(np.sum(key_mass[om]) / max(vis_total, eps))

    wrist_ratio: float | None = None
    if agentview_token_mask is not None and wrist_token_mask is not None:
        am = np.asarray(agentview_token_mask, dtype=bool).reshape(-1)
        wm = np.asarray(wrist_token_mask, dtype=bool).reshape(-1)
        wrist_ratio = float(np.sum(key_mass[wm]) / max(float(np.sum(key_mass[am])), eps))

    return {
        "distractor_attn_hijack_ratio": distractor_hijack,
        "occlusion_mask_attn_leakage": occl_leakage,
        "wrist_to_agentview_attn_ratio": wrist_ratio,
    }


# ---------------------------------------------------------------------------
# PyTorch Forward Cutpoint Capture & Live Closed-Loop Gauge Injection
# ---------------------------------------------------------------------------


def _extract_primary_tensor(output: Any) -> Any:
    if isinstance(output, (tuple, list)) and output:
        return output[0]
    if isinstance(output, Mapping):
        for k in ("last_hidden_state", "hidden_states", "pooler_output", "features"):
            if k in output:
                return output[k]
    return output


def _pool_to_1d_numpy(tensor: Any, pool: str = "mean") -> np.ndarray:
    """Pool a PyTorch tensor, JAX array, or NumPy array to a 1-D float32 vector."""
    if hasattr(tensor, "detach"):
        arr = tensor.detach().float().cpu().numpy()
    else:
        arr = np.asarray(tensor, dtype=np.float32)
    if arr.ndim == 0:
        return arr.reshape(1)
    if arr.ndim == 1:
        return arr
    if arr.ndim == 2:
        return arr[0] if arr.shape[0] == 1 else np.mean(arr, axis=0)
    # 3-D (B, T, D) or 4-D (B, C, H, W)
    if arr.ndim == 4:
        arr = np.mean(arr, axis=(2, 3))
        return arr[0] if arr.shape[0] == 1 else np.mean(arr, axis=0)
    if pool == "last":
        return arr[0, -1, :]
    return np.mean(arr[0], axis=0)


def apply_gauge_to_array(
    arr: np.ndarray,
    gauge_map: LinearGaugeMap,
    *,
    mode: str = "delta_shift",
) -> np.ndarray:
    """Apply a fitted ``LinearGaugeMap`` to a NumPy latent tensor ``(..., D)``."""
    if mode not in {"replace_tokens", "delta_shift"}:
        raise ValueError(f"Unsupported gauge injection mode: {mode!r}")
    a = np.asarray(arr)
    orig_dtype = a.dtype
    af = a.astype(np.float64, copy=False)
    if mode == "delta_shift" and af.ndim == 3:
        pooled = np.mean(af, axis=1)  # (B, D)
        aligned = gauge_map.transform(pooled)
        delta = (aligned - pooled)[:, None, :]
        out = af + delta
    else:
        out = gauge_map.transform(af)
    return np.ascontiguousarray(out.astype(orig_dtype, copy=False))


def serialize_gauge_spec(
    gauge_map: LinearGaugeMap,
    cutpoint: str,
    *,
    mode: str = "delta_shift",
    as_lists: bool = False,
) -> dict[str, Any]:
    """Serialize ``LinearGaugeMap`` for RPC worker injection (Tier 2: AVA/TBD/GR00T/RoVLA).

    Allows isolated worker processes to reconstruct and inject ``W_gauge`` inside their own
    forward pass without shipping full activation tensors across RPC boundaries per step.
    """
    if mode not in {"replace_tokens", "delta_shift"}:
        raise ValueError(f"Unsupported gauge injection mode: {mode!r}")
    canon = normalize_cutpoint_name(cutpoint)

    def _pack(arr: np.ndarray | None) -> Any:
        if arr is None:
            return None
        a32 = np.asarray(arr, dtype=np.float32)
        return a32.tolist() if as_lists else a32

    rm = gauge_map.ridge_model
    return {
        "schema": "vla-diag-gauge-spec-v1",
        "cutpoint": canon,
        "cutpoint_short": cutpoint_to_shorthand(canon),
        "mode": mode,
        "weight": _pack(rm.weight),
        "bias": _pack(rm.bias),
        "x_mean": _pack(rm.x_mean),
        "x_scale": _pack(rm.x_scale),
        "best_lambda": float(rm.best_lambda),
        "pca_mean": _pack(gauge_map.pca_mean),
        "pca_components": _pack(gauge_map.pca_components),
        "is_shuffled_null": bool(gauge_map.is_shuffled_null),
        "n_cal_episodes": int(gauge_map.n_cal_episodes),
        "offline_r2_val": float(gauge_map.offline_r2_val),
    }


def deserialize_gauge_spec(spec: Mapping[str, Any]) -> tuple[str, LinearGaugeMap, str]:
    """Reconstruct ``(canonical_cutpoint, LinearGaugeMap, mode)`` inside an RPC worker."""
    canon = normalize_cutpoint_name(str(spec["cutpoint"]))
    mode = str(spec.get("mode", "delta_shift"))
    rm = FrozenRidgeModel(
        weight=np.asarray(spec["weight"], dtype=np.float64),
        bias=np.asarray(spec["bias"], dtype=np.float64),
        x_mean=np.asarray(spec["x_mean"], dtype=np.float64),
        x_scale=np.asarray(spec["x_scale"], dtype=np.float64),
        best_lambda=float(spec.get("best_lambda", 1.0)),
    )
    pca_mean = (
        np.asarray(spec["pca_mean"], dtype=np.float64)
        if spec.get("pca_mean") is not None
        else None
    )
    pca_comp = (
        np.asarray(spec["pca_components"], dtype=np.float64)
        if spec.get("pca_components") is not None
        else None
    )
    gmap = LinearGaugeMap(
        ridge_model=rm,
        pca_mean=pca_mean,
        pca_components=pca_comp,
        is_shuffled_null=bool(spec.get("is_shuffled_null", False)),
        n_cal_episodes=int(spec.get("n_cal_episodes", 0)),
        offline_r2_val=float(spec.get("offline_r2_val", float("nan"))),
    )
    return canon, gmap, mode


class CutpointHookManager:
    """Context manager capturing detached CPU pooled latents at ``C1/C2/C3``.

    Handles multi-call shared modules cleanly (e.g., ``pi0.5`` / ``SmolVLA`` calling
    a shared vision tower once per camera including zero-padded dummy views, and calling
    ``gemma_expert.model.norm`` across 10 flow-matching ODE steps):
    - ``multi_call="auto"`` (default): averages across all forward calls for ``C1_vision_encoder``
      (preserving active cameras instead of being overwritten by a trailing dummy view) and
      retains the final call for ``C2_vlm_fusion`` / ``C3_action_head_in`` (final ODE step).
    - ``multi_call="mean"`` or ``"last"`` overrides uniformly across all cutpoints.
    """

    def __init__(
        self,
        modules: Mapping[str, Any],
        *,
        pool: str = "mean",
        store_dtype: str = "float16",
        multi_call: str = "auto",
    ):
        if multi_call not in {"auto", "mean", "last"}:
            raise ValueError(f"Unsupported multi_call mode: {multi_call!r}")
        self.modules = {normalize_cutpoint_name(k): v for k, v in modules.items()}
        self.pool = pool
        self.store_dtype = np.float16 if store_dtype == "float16" else np.float32
        self.multi_call = multi_call
        self._handles: list[Any] = []
        self._calls: dict[str, list[np.ndarray]] = {}
        self.latest: dict[str, np.ndarray] = {}

    def attach(self) -> "CutpointHookManager":
        self.detach()
        for name, mod in self.modules.items():
            def _make_hook(cp_name: str) -> Callable[..., None]:
                def _hook(_module: Any, _inputs: Any, output: Any) -> None:
                    t = _extract_primary_tensor(output)
                    if hasattr(t, "detach") or isinstance(t, np.ndarray):
                        vec = _pool_to_1d_numpy(t, pool=self.pool)
                        self._calls.setdefault(cp_name, []).append(vec)
                        self.latest[cp_name] = vec.astype(self.store_dtype, copy=False)
                return _hook
            self._handles.append(mod.register_forward_hook(_make_hook(name)))
        return self

    def detach(self) -> None:
        for h in self._handles:
            h.remove()
        self._handles.clear()

    def pop_step_calls(self) -> dict[str, list[np.ndarray]]:
        """Return and clear the raw per-call list for each cutpoint (for per-view analysis)."""
        snap = {
            k: [v.astype(self.store_dtype, copy=False) for v in vals]
            for k, vals in self._calls.items()
        }
        self._calls.clear()
        self.latest.clear()
        return snap

    def pop_step(self) -> dict[str, np.ndarray]:
        snap: dict[str, np.ndarray] = {}
        for cp_name, vals in self._calls.items():
            if not vals:
                continue
            use_mean = (
                (self.multi_call == "mean")
                or (self.multi_call == "auto" and cp_name == "C1_vision_encoder")
            )
            agg = np.mean(np.stack(vals, axis=0), axis=0) if (use_mean and len(vals) > 1) else vals[-1]
            snap[cp_name] = agg.astype(self.store_dtype, copy=False)
        self._calls.clear()
        self.latest.clear()
        return snap

    def __enter__(self) -> "CutpointHookManager":
        return self.attach()

    def __exit__(self, *_exc: Any) -> None:
        self.detach()


class GaugeInjectionHook:
    """Live closed-loop hook injecting ``LinearGaugeMap`` at one cutpoint (INTACT App. G).

    Replaces the module output's mean/token representation with ``gauge_map.transform(...)``
    in-flight during live LIBERO/RoboTwin rollouts while preserving exact shape, dtype, device.
    Works natively on PyTorch ``nn.Module`` outputs and transparently on NumPy mock modules.
    """

    def __init__(self, module: Any, gauge_map: LinearGaugeMap, *, mode: str = "delta_shift"):
        if mode not in {"replace_tokens", "delta_shift"}:
            raise ValueError(f"Unsupported gauge injection mode: {mode!r}")
        self.module = module
        self.gauge_map = gauge_map
        self.mode = mode
        self._handle: Any | None = None

    def attach(self) -> "GaugeInjectionHook":
        self.detach()

        def _hook(_mod: Any, _inputs: Any, output: Any) -> Any:
            t = _extract_primary_tensor(output)
            if hasattr(t, "detach"):
                torch = _require_torch()
                orig_dtype = t.dtype
                orig_device = t.device
                arr = t.detach().float().cpu().numpy()
                new_arr = apply_gauge_to_array(arr, self.gauge_map, mode=self.mode)
                new_t: Any = torch.from_numpy(new_arr).to(device=orig_device, dtype=orig_dtype)
            elif isinstance(t, np.ndarray):
                new_t = apply_gauge_to_array(t, self.gauge_map, mode=self.mode)
            else:
                return output

            if hasattr(output, "last_hidden_state"):
                try:
                    return type(output)(**{**dict(output), "last_hidden_state": new_t})
                except Exception:
                    output.last_hidden_state = new_t
                    return output
            if isinstance(output, dict) and "last_hidden_state" in output:
                cloned = dict(output)
                cloned["last_hidden_state"] = new_t
                return cloned
            if isinstance(output, tuple):
                return (new_t,) + output[1:]
            if isinstance(output, list):
                return [new_t] + output[1:]
            return new_t

        self._handle = self.module.register_forward_hook(_hook)
        return self

    def detach(self) -> None:
        if self._handle is not None:
            self._handle.remove()
            self._handle = None

    def __enter__(self) -> "GaugeInjectionHook":
        return self.attach()

    def __exit__(self, *_exc: Any) -> None:
        self.detach()


# ---------------------------------------------------------------------------
# 4-Tier Unified Probe Driver (PyTorch / RPC / INTACT-zero CUDA Graph / JAX)
# ---------------------------------------------------------------------------


def _iter_adapter_chain(policy: Any) -> list[Any]:
    seen: set[int] = set()
    chain: list[Any] = []
    for obj in (policy, getattr(policy, "adapter", None), getattr(policy, "backend", None)):
        if obj is not None and id(obj) not in seen:
            seen.add(id(obj))
            chain.append(obj)
    return chain


def detect_adapter_tier(policy: Any) -> tuple[str, Any]:
    """Detect which of the 4 locked probe tiers ``policy`` implements (eval-v2 Sec. 7).

    Returns ``(tier, target_obj)`` where ``tier`` is one of:
    - ``"jax"``: Functional JAX/Flax adapter exposing ``predict_with_probes(...)``
      with ``get_probe_modules() -> None`` or ``supports_torch_hooks = False``.
    - ``"rpc"``: Isolated worker / RPC proxy exposing ``set_probe_config(cutpoints, gauge_spec)``.
    - ``"intact_cuda_graph"``: Compiled/CUDA-Graph adapter exposing ``probe_mode`` / ``set_probe_mode``.
    - ``"pytorch"``: Standard in-process PyTorch adapter exposing ``get_probe_modules()``.
    """
    chain = _iter_adapter_chain(policy)

    # Tier 4: JAX/Flax Native (pi0-fast, JAX pi0.5)
    for obj in chain:
        if callable(getattr(obj, "predict_with_probes", None)):
            no_hooks = getattr(obj, "supports_torch_hooks", True) is False
            getter = getattr(obj, "get_probe_modules", None)
            if no_hooks or (callable(getter) and getter() is None):
                return "jax", obj

    # Tier 2: Isolated Worker / RPC (AVA-VLA, TBD-VLA, GR00T-N1.7, RoVLA)
    for obj in chain:
        if callable(getattr(obj, "set_probe_config", None)):
            return "rpc", obj

    # Tier 3: Compiled / CUDA Graph (INTACT-zero junhanpro @ 6bed47a)
    for obj in chain:
        if callable(getattr(obj, "set_probe_mode", None)) or hasattr(obj, "probe_mode"):
            return "intact_cuda_graph", obj

    # Tier 1: In-Process PyTorch (OpenVLA-OFT, UniVLA, CogACT, MolmoAct2, SmolVLA, PyTorch pi0.5)
    return "pytorch", policy


class UnifiedProbeDriver:
    """Single-loop 4-tier context manager for Stage 3D capture & live Gauge Control.

    Transparently drives all 12 VLA-Diag adapters under one uniform API::

        with UnifiedProbeDriver(policy, cutpoints=("C1", "C2", "C3")) as drv:
            action, feats = drv.predict_step(vla_obs)
            # feats has canonical keys {"C1_vision_encoder", "C2_vlm_fusion", "C3_action_head_in"}
    """

    def __init__(
        self,
        policy: Any,
        *,
        cutpoints: Sequence[str] = CANONICAL_CUTPOINTS,
        gauge_map: LinearGaugeMap | None = None,
        gauge_cutpoint: str | None = None,
        gauge_mode: str = "delta_shift",
        pool: str = "mean",
        store_dtype: str = "float16",
        tier: str = "auto",
        rpc_json_lists: bool = False,
    ):
        self.policy = policy
        self.requested_cutpoints: tuple[str, ...] = tuple(
            normalize_cutpoint_name(c) for c in cutpoints
        )
        self.requested_shorthand: tuple[str, ...] = tuple(
            cutpoint_to_shorthand(c) for c in self.requested_cutpoints
        )
        self.gauge_map = gauge_map
        self.gauge_cutpoint = (
            normalize_cutpoint_name(gauge_cutpoint) if gauge_cutpoint is not None else None
        )
        self.gauge_mode = gauge_mode
        self.pool = pool
        self.store_dtype_str = store_dtype
        self.store_dtype = np.float16 if store_dtype == "float16" else np.float32
        self.rpc_json_lists = bool(rpc_json_lists)

        detected_tier, target = detect_adapter_tier(policy)
        self.tier: str = detected_tier if tier == "auto" else str(tier)
        self._target: Any = target

        self._hook_mgr: CutpointHookManager | None = None
        self._gauge_hook: GaugeInjectionHook | None = None
        self._prev_probe_mode: bool | None = None
        self._jax_gauge_fn: Callable[[np.ndarray], np.ndarray] | None = None
        self._jax_takes_three_args: bool = False
        self.active_cutpoints: tuple[str, ...] = self.requested_cutpoints

    def _set_intact_probe_mode(self, enabled: bool) -> None:
        setter = getattr(self._target, "set_probe_mode", None)
        if callable(setter):
            setter(bool(enabled))
        else:
            setattr(self._target, "probe_mode", bool(enabled))

    def _normalize_feature_dict(self, raw: Mapping[str, Any] | None) -> dict[str, np.ndarray]:
        if not raw:
            return {}
        out: dict[str, np.ndarray] = {}
        req = set(self.requested_cutpoints)
        for k, val in raw.items():
            if val is None:
                continue
            canon = normalize_cutpoint_name(str(k))
            if req and canon not in req:
                continue
            vec = _pool_to_1d_numpy(val, pool=self.pool)
            out[canon] = vec.astype(self.store_dtype, copy=False)
        return out

    def _build_jax_gauge_fn(self) -> Callable[[np.ndarray], np.ndarray] | None:
        if self.gauge_map is None or self.gauge_cutpoint is None:
            return None
        gmap = self.gauge_map
        gmode = self.gauge_mode
        canon = self.gauge_cutpoint

        def _gauge_fn(z: np.ndarray) -> np.ndarray:
            return apply_gauge_to_array(np.asarray(z), gmap, mode=gmode)

        setattr(_gauge_fn, "cutpoint", canon)
        setattr(_gauge_fn, "cutpoint_short", cutpoint_to_shorthand(canon))
        setattr(_gauge_fn, "mode", gmode)
        return _gauge_fn

    def __enter__(self) -> "UnifiedProbeDriver":
        if self.tier == "intact_cuda_graph":
            self._prev_probe_mode = bool(getattr(self._target, "probe_mode", False))
            self._set_intact_probe_mode(True)

        if self.tier in {"pytorch", "intact_cuda_graph"}:
            all_mods = resolve_probe_modules(self.policy)
            selected = {
                k: v for k, v in all_mods.items() if k in set(self.requested_cutpoints)
            } or all_mods
            if not selected:
                raise RuntimeError(
                    f"No C1/C2/C3 probe modules resolved on tier={self.tier!r} policy "
                    f"{getattr(self.policy, 'name', type(self.policy).__name__)}; "
                    "implement adapter.get_probe_modules()."
                )
            self.active_cutpoints = tuple(selected.keys())
            self._hook_mgr = CutpointHookManager(
                selected, pool=self.pool, store_dtype=self.store_dtype_str
            ).attach()
            if self.gauge_map is not None and self.gauge_cutpoint is not None:
                if self.gauge_cutpoint not in all_mods:
                    raise RuntimeError(
                        f"Gauge cutpoint {self.gauge_cutpoint!r} not found in modules {list(all_mods)}"
                    )
                self._gauge_hook = GaugeInjectionHook(
                    all_mods[self.gauge_cutpoint], self.gauge_map, mode=self.gauge_mode
                ).attach()

        elif self.tier == "rpc":
            gauge_spec = (
                serialize_gauge_spec(
                    self.gauge_map,
                    self.gauge_cutpoint,
                    mode=self.gauge_mode,
                    as_lists=self.rpc_json_lists,
                )
                if (self.gauge_map is not None and self.gauge_cutpoint is not None)
                else None
            )
            self._target.set_probe_config(
                cutpoints=self.requested_shorthand,
                gauge_spec=gauge_spec,
            )
            self.active_cutpoints = self.requested_cutpoints

        elif self.tier == "jax":
            self._jax_gauge_fn = self._build_jax_gauge_fn()
            sig = inspect.signature(self._target.predict_with_probes)
            pos_params = [
                p
                for p in sig.parameters.values()
                if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
                and p.default is inspect.Parameter.empty
            ]
            self._jax_takes_three_args = len(pos_params) >= 3
            self.active_cutpoints = self.requested_cutpoints
        else:
            raise ValueError(f"Unsupported UnifiedProbeDriver tier: {self.tier!r}")

        return self

    def predict_step(
        self,
        observation: Any,
        *,
        prefer_chunk: bool = False,
    ) -> tuple[np.ndarray, dict[str, np.ndarray]]:
        """Run one forward prediction step and return ``(action, canonical_probe_features)``.

        When ``prefer_chunk=True`` and the policy exposes stateless ``predict_chunk(obs)``,
        invokes ``predict_chunk`` so chunked policies execute a fresh forward pass without
        consuming or corrupting their closed-loop action queue.
        """
        if self.tier in {"pytorch", "intact_cuda_graph"}:
            assert self._hook_mgr is not None
            # Discard any stale activations captured during unprobed rollout steps.
            self._hook_mgr.pop_step()
            if prefer_chunk and hasattr(self.policy, "predict_chunk"):
                chunk = np.asarray(self.policy.predict_chunk(observation), dtype=np.float32)
                action = chunk[0] if chunk.ndim >= 2 else chunk
            else:
                action = np.asarray(self.policy.predict(observation), dtype=np.float32)
            feats = self._hook_mgr.pop_step()
            return action, feats

        if self.tier == "rpc":
            action = np.asarray(self.policy.predict(observation), dtype=np.float32)
            raw_feats: Mapping[str, Any] | None = None
            for obj in _iter_adapter_chain(self.policy):
                diag = getattr(obj, "last_diagnostics", None)
                if isinstance(diag, Mapping) and "probe_features" in diag:
                    raw_feats = diag["probe_features"]
                    break
            return action, self._normalize_feature_dict(raw_feats)

        if self.tier == "jax":
            if self._jax_takes_three_args and hasattr(observation, "images"):
                action, raw_feats = self._target.predict_with_probes(
                    observation.images,
                    observation.language,
                    observation.proprioception,
                    cutpoints=self.requested_shorthand,
                    gauge_fn=self._jax_gauge_fn,
                )
            else:
                action, raw_feats = self._target.predict_with_probes(
                    observation,
                    cutpoints=self.requested_shorthand,
                    gauge_fn=self._jax_gauge_fn,
                )
            return np.asarray(action, dtype=np.float32), self._normalize_feature_dict(raw_feats)

        raise RuntimeError(f"Unexpected tier state: {self.tier!r}")

    def __exit__(self, *_exc: Any) -> None:
        if self._gauge_hook is not None:
            self._gauge_hook.detach()
            self._gauge_hook = None
        if self._hook_mgr is not None:
            self._hook_mgr.detach()
            self._hook_mgr = None
        if self.tier == "intact_cuda_graph" and self._prev_probe_mode is not None:
            self._set_intact_probe_mode(self._prev_probe_mode)
            self._prev_probe_mode = None
        if self.tier == "rpc":
            self._target.set_probe_config(cutpoints=None, gauge_spec=None)


# ---------------------------------------------------------------------------
# RTX 5090 32 GB / H20-3e 141 GB VRAM Watchdog
# ---------------------------------------------------------------------------


@dataclass
class VRAMWatchdog:
    """Guardrail enforcing RTX 5090 32 GB limits with H20-2/H20-3 (141 GB) escalation."""

    warn_gb: float = 27.0
    hard_limit_gb: float = 30.5

    def check(self, tag: str = "") -> dict[str, Any]:
        torch = _require_torch()
        if not torch.cuda.is_available():
            return {"cuda": False, "allocated_gb": 0.0, "peak_gb": 0.0, "status": "cpu"}
        alloc = float(torch.cuda.memory_allocated() / (1024 ** 3))
        peak = float(torch.cuda.max_memory_allocated() / (1024 ** 3))
        status = "green"
        if peak >= self.hard_limit_gb:
            status = "red_escalate_h20"
        elif peak >= self.warn_gb:
            status = "yellow_tight"
        return {
            "cuda": True,
            "tag": tag,
            "allocated_gb": round(alloc, 2),
            "peak_gb": round(peak, 2),
            "warn_gb": self.warn_gb,
            "hard_limit_gb": self.hard_limit_gb,
            "status": status,
        }


# ---------------------------------------------------------------------------
# Compressed Episode-Disjoint Probe Cache (.npz)
# ---------------------------------------------------------------------------


@dataclass
class EpisodeProbeCache:
    """Episode-aligned feature/target store for Stage 3D-Zero & Stage 3D-Post probes."""

    episode_ids: np.ndarray                         # (N,) int or str
    task_ids: np.ndarray                            # (N,) int
    suites: np.ndarray                              # (N,) str
    cutpoints_clean: dict[str, np.ndarray] = field(default_factory=dict)
    cutpoints_pert: dict[str, np.ndarray] = field(default_factory=dict)
    pred_actions_clean: np.ndarray | None = None    # (N, D_a)
    pred_actions_pert: np.ndarray | None = None     # (N, D_a)
    expert_actions: np.ndarray | None = None        # (N, D_a)
    gt_target_obj_3d: np.ndarray | None = None      # (N, 3) or (N, 6)
    gt_eef_6d: np.ndarray | None = None             # (N, 6) or (N, 7)
    metadata: dict[str, Any] = field(default_factory=dict)

    def save(self, path: str | Path) -> Path:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        arrays: dict[str, Any] = {
            "episode_ids": self.episode_ids,
            "task_ids": self.task_ids,
            "suites": self.suites,
            "metadata_json": np.array(json.dumps(self.metadata, sort_keys=True)),
        }
        for cp, arr in self.cutpoints_clean.items():
            arrays[f"clean__{cp}"] = arr
        for cp, arr in self.cutpoints_pert.items():
            arrays[f"pert__{cp}"] = arr
        for name in (
            "pred_actions_clean",
            "pred_actions_pert",
            "expert_actions",
            "gt_target_obj_3d",
            "gt_eef_6d",
        ):
            val = getattr(self, name)
            if val is not None:
                arrays[name] = val
        np.savez_compressed(out, **arrays)
        return out

    @classmethod
    def load(cls, path: str | Path) -> "EpisodeProbeCache":
        with np.load(Path(path), allow_pickle=False) as data:
            meta = json.loads(str(data["metadata_json"].item())) if "metadata_json" in data else {}
            cp_clean: dict[str, np.ndarray] = {}
            cp_pert: dict[str, np.ndarray] = {}
            for k in data.files:
                if k.startswith("clean__"):
                    cp_clean[k[len("clean__") :]] = data[k]
                elif k.startswith("pert__"):
                    cp_pert[k[len("pert__") :]] = data[k]
            return cls(
                episode_ids=data["episode_ids"],
                task_ids=data["task_ids"],
                suites=data["suites"],
                cutpoints_clean=cp_clean,
                cutpoints_pert=cp_pert,
                pred_actions_clean=data["pred_actions_clean"] if "pred_actions_clean" in data else None,
                pred_actions_pert=data["pred_actions_pert"] if "pred_actions_pert" in data else None,
                expert_actions=data["expert_actions"] if "expert_actions" in data else None,
                gt_target_obj_3d=data["gt_target_obj_3d"] if "gt_target_obj_3d" in data else None,
                gt_eef_6d=data["gt_eef_6d"] if "gt_eef_6d" in data else None,
                metadata=meta,
            )
