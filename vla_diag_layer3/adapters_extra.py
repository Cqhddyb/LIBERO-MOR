"""Zero-fork probe-enabled LIBERO policy adapters for Layer 3 (5090-12~15 / H20-2~3).

Plugs directly into ``vla_diag_layer3.run_stage3a`` and ``run_stage3d_zero`` via
``--policy vla_diag_layer3.adapters_extra:<factory_name>`` without modifying upstream
``LIBERO-MOR`` files owned by ``model-experiments``.

All adapters expose:
- ``reset()`` / ``predict(observation)`` / ``predict_chunk(observation)`` / ``close()``
- ``get_probe_modules() -> {"C1", "C2", "C3"}`` (Tier 1 In-Process PyTorch contract)
- ``last_diagnostics`` (``tokenizer_max_length``, ``prompt_token_len``, ``tokenizer_truncated``,
  ``replan_horizon``, ``norm_stats_ref``)
"""

from __future__ import annotations

import datetime
import hashlib
import importlib
import inspect
import json
import os
import sys
from collections import deque
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np

from .hooks_torch import resolve_probe_modules
from .stage3a_controls import compute_zero_norm_shock


def quat2axisangle(quat: np.ndarray) -> np.ndarray:
    """Robosuite-compatible quaternion ``(x, y, z, w)`` -> axis-angle ``(3,)``."""
    q = np.asarray(quat, dtype=np.float64).reshape(-1).copy()
    if q.size < 4:
        return np.zeros(3, dtype=np.float32)
    q[3] = np.clip(q[3], -1.0, 1.0)
    den = np.sqrt(max(0.0, 1.0 - q[3] * q[3]))
    if den < 1e-8:
        return np.zeros(3, dtype=np.float32)
    return ((q[:3] * 2.0 * np.arccos(q[3])) / den).astype(np.float32)


def extract_libero_rgb(observation: Any, *, wrist: bool = False) -> np.ndarray:
    """Extract HWC uint8 RGB image and apply LIBERO 180-deg flip for raw MuJoCo keys."""
    images = getattr(observation, "images", {}) or {}
    raw = getattr(observation, "raw", None) or {}
    keys = (
        ("robot0_eye_in_hand_image", "wrist_image", "eye_in_hand_image")
        if wrist
        else ("agentview_image", "full_image", "front_image")
    )
    img = None
    for k in keys:
        if k in images:
            img = images[k]
            break
    if img is None and images:
        img = next(iter(images.values()))
    if img is None:
        raise ValueError(f"Missing {'wrist' if wrist else 'agentview'} RGB image in observation")
    arr = np.asarray(img)
    if arr.ndim != 3 or arr.shape[-1] < 3:
        raise ValueError(f"Expected HWC RGB image, got {arr.shape}")
    arr = arr[..., :3]
    if np.issubdtype(arr.dtype, np.floating) and float(np.nanmax(arr)) <= 1.5:
        arr = arr * 255.0
    arr = np.ascontiguousarray(np.clip(arr, 0, 255).astype(np.uint8))
    if any(k in raw for k in ("agentview_image", "robot0_eye_in_hand_image")) or any(
        k in images for k in ("agentview_image", "robot0_eye_in_hand_image")
    ):
        arr = np.ascontiguousarray(arr[::-1, ::-1])
    return arr


def extract_libero_state8(observation: Any) -> np.ndarray:
    """Build standard 8-D LIBERO proprio vector ``[eef_pos(3), axisangle(3), gripper_qpos(2)]``."""
    prop = getattr(observation, "proprioception", {}) or {}
    raw = getattr(observation, "raw", None) or {}
    src = prop if all(k in prop for k in ("robot0_eef_pos", "robot0_eef_quat", "robot0_gripper_qpos")) else raw
    if all(k in src for k in ("robot0_eef_pos", "robot0_eef_quat", "robot0_gripper_qpos")):
        eef_pos = np.asarray(src["robot0_eef_pos"], dtype=np.float32).reshape(-1)[:3]
        eef_quat = np.asarray(src["robot0_eef_quat"], dtype=np.float32).reshape(-1)[:4]
        grip = np.asarray(src["robot0_gripper_qpos"], dtype=np.float32).reshape(-1)[:2]
        # Respect zeroed proprioception cleanly (zero quat -> zero axis-angle).
        aa = np.zeros(3, dtype=np.float32) if float(np.linalg.norm(eef_quat)) < 1e-8 else quat2axisangle(eef_quat)
        return np.concatenate([eef_pos, aa, grip], axis=0).astype(np.float32)
    if "robot0_proprio" in src:
        st = np.asarray(src["robot0_proprio"], dtype=np.float32).reshape(-1)
        return np.pad(st[:8], (0, max(0, 8 - st.size))).astype(np.float32)
    return np.zeros(8, dtype=np.float32)


def ensure_non_interactive_libero_config(
    libero_repo: str | Path,
    assets_dir: str | Path | None = None,
) -> Path:
    """Ensure ``LIBERO_CONFIG_PATH`` points to a valid non-interactive ``config.yaml``."""
    repo = Path(libero_repo).resolve()
    base = repo / "libero" / "libero"
    cfg_dir = Path(os.environ.get("LIBERO_CONFIG_PATH", "") or (Path.home() / ".libero"))
    cfg_file = cfg_dir / "config.yaml"
    if cfg_file.exists() and assets_dir is None:
        return cfg_file

    resolved_assets = Path(assets_dir).resolve() if assets_dir else (base / "assets")
    # If assets_dir override was explicitly provided, write a dedicated config dir under /tmp
    # so we never mutate another session's ~/.libero/config.yaml and parallel shards never collide.
    if assets_dir is not None:
        uid = os.getuid() if hasattr(os, "getuid") else 0
        key_hash = hashlib.sha1(f"{repo}|{resolved_assets}".encode("utf-8")).hexdigest()[:8]
        cfg_dir = Path("/tmp") / f"libero_cfg_layer3_{uid}_{key_hash}"
        cfg_file = cfg_dir / "config.yaml"
        os.environ["LIBERO_CONFIG_PATH"] = str(cfg_dir)

    cfg_dir.mkdir(parents=True, exist_ok=True)
    yaml_text = (
        f"benchmark_root: {base}\n"
        f"bddl_files: {base / 'bddl_files'}\n"
        f"init_states: {base / 'init_files'}\n"
        f"datasets: {repo / 'datasets'}\n"
        f"assets: {resolved_assets}\n"
    )
    tmp_file = cfg_dir / f".config.yaml.{os.getpid()}.tmp"
    tmp_file.write_text(yaml_text, encoding="utf-8")
    os.replace(tmp_file, cfg_file)
    return cfg_file


class _ThreeArgPolicyBridge:
    """Bridge a LIBERO-MOR 3-arg ``VLAPolicy`` into the 1-arg ``VLAObservation`` interface."""

    def __init__(self, inner: Any):
        self.inner = inner
        self.name = getattr(inner, "name", type(inner).__name__)

    @property
    def last_diagnostics(self) -> Any:
        return getattr(self.inner, "last_diagnostics", {})

    def get_probe_modules(self) -> Any:
        if hasattr(self.inner, "get_probe_modules"):
            return self.inner.get_probe_modules()
        return None

    def reset(self) -> None:
        if hasattr(self.inner, "reset"):
            self.inner.reset()

    def predict(self, observation: Any) -> np.ndarray:
        raw_obs = dict(getattr(observation, "raw", None) or getattr(observation, "images", {}) or {})
        raw_obs.update(getattr(observation, "images", {}) or {})
        prop = getattr(observation, "proprioception", {}) or {}
        raw_obs.update(prop)
        lang = str(getattr(observation, "language", "") or "")
        return np.asarray(self.inner.predict(raw_obs, lang, prop), dtype=np.float32)

    def close(self) -> None:
        if hasattr(self.inner, "close"):
            self.inner.close()


def _expects_three_arg_predict(policy_obj: Any) -> bool:
    pred = getattr(policy_obj, "predict", None)
    if pred is None:
        return False
    try:
        sig = inspect.signature(pred)
    except (TypeError, ValueError):
        return False
    pos = [
        p
        for p in sig.parameters.values()
        if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    ]
    return len(pos) >= 3


def load_layer3_policy(
    policy: str,
    *,
    checkpoint: str | None = None,
    suites: Sequence[str] = (),
    policy_kwargs_json: str | None = None,
    policy_target: str | None = None,
    seed: int = 0,
    build_kwargs_fn: Any | None = None,
) -> Any:
    """Load a Layer 3 policy supporting both ``module:factory`` and ``LIBERO-MOR`` registry names.

    Returns an adapter implementing the 1-arg ``predict(VLAObservation)`` contract used by
    ``Stage3APolicyWrapper`` and ``UnifiedProbeDriver`` (and preserves ``predict_chunk`` /
    ``get_probe_modules`` / ``last_diagnostics``).
    """
    raw_kwargs: dict[str, Any] = json.loads(policy_kwargs_json) if policy_kwargs_json else {}
    target_spec: str | None = None
    if ":" in str(policy):
        target_spec = str(policy)
    elif str(policy).lower() in {"external", "checkpoint"} and policy_target:
        target_spec = str(policy_target)

    if target_spec is not None:
        mod_name, attr_name = target_spec.split(":", 1)
        factory = getattr(importlib.import_module(mod_name), attr_name)
        kwargs = dict(raw_kwargs)
        if checkpoint:
            kwargs.setdefault("checkpoint_path", str(checkpoint))
        uniq_suites = list(dict.fromkeys(str(s) for s in suites))
        if len(uniq_suites) == 1:
            try:
                sig = inspect.signature(factory)
                if "suite" in sig.parameters:
                    kwargs.setdefault("suite", uniq_suites[0])
            except (TypeError, ValueError):
                pass
        obj = factory(**kwargs) if callable(factory) else factory
        return _ThreeArgPolicyBridge(obj) if _expects_three_arg_predict(obj) else obj

    from libero.libero.benchmark.vla_policy import create_policy  # type: ignore

    if build_kwargs_fn is not None:
        kwargs = build_kwargs_fn(
            policy,
            checkpoint=checkpoint,
            suites=suites,
            policy_kwargs_json=policy_kwargs_json,
            policy_target=policy_target,
            seed=seed,
        )
    else:
        kwargs = dict(raw_kwargs)
        if checkpoint:
            kwargs.setdefault("checkpoint_path", str(checkpoint))
    obj = create_policy(policy, **kwargs)
    # Unwrap AdapterVLAPolicy to access the underlying 1-arg VLAAdapter & PyTorch model directly.
    if hasattr(obj, "adapter") and not _expects_three_arg_predict(obj.adapter):
        return obj.adapter
    return _ThreeArgPolicyBridge(obj) if _expects_three_arg_predict(obj) else obj


# ---------------------------------------------------------------------------
# 1. SmolVLA (lerobot >= 0.4, lerobot/smolvla_libero)
# ---------------------------------------------------------------------------


class SmolVLALiberoPolicy:
    """Probe-enabled LeRobot >= 0.4 SmolVLA adapter for LIBERO-MOR Stage 3A & 3D-Zero."""

    def __init__(
        self,
        checkpoint_path: str | Path,
        *,
        device: str = "cuda:0",
        n_action_steps: int | None = None,
        flip_gripper_sign: bool = False,
    ):
        import torch
        from lerobot.configs.policies import PreTrainedConfig
        from lerobot.policies.factory import make_pre_post_processors
        from lerobot.policies.smolvla.modeling_smolvla import SmolVLAPolicy

        self.checkpoint_path = Path(checkpoint_path).resolve()
        self.device = torch.device(device)
        self.name = "SmolVLA"
        self.flip_gripper_sign = bool(flip_gripper_sign)
        cfg = PreTrainedConfig.from_pretrained(str(self.checkpoint_path))
        if hasattr(cfg, "load_vlm_weights"):
            cfg.load_vlm_weights = False
        self.model = SmolVLAPolicy.from_pretrained(str(self.checkpoint_path), config=cfg)
        self.model.to(self.device)
        self.model.eval()
        self.preprocessor, self.postprocessor = make_pre_post_processors(
            policy_cfg=self.model.config,
            pretrained_path=str(self.checkpoint_path),
        )
        self.replan_horizon = int(
            n_action_steps if n_action_steps is not None else getattr(self.model.config, "n_action_steps", 10)
        )
        self.tokenizer_max_length = int(getattr(self.model.config, "tokenizer_max_length", 48))
        self._tokenizer = self._find_tokenizer()
        self._chunk_queue: deque[np.ndarray] = deque()
        self.last_diagnostics: dict[str, Any] = {
            "tokenizer_max_length": self.tokenizer_max_length,
            "replan_horizon": self.replan_horizon,
            "norm_stats_ref": str(self.checkpoint_path / "policy_preprocessor_step_5_normalizer_processor.safetensors"),
        }

    def _find_tokenizer(self) -> Any | None:
        for step in getattr(self.preprocessor, "steps", []):
            tok = getattr(step, "tokenizer", None) or getattr(step, "input_tokenizer", None)
            if tok is not None:
                return tok
        return None

    def get_probe_modules(self) -> dict[str, Any]:
        mods = resolve_probe_modules(self.model)
        if mods:
            return mods
        # Explicit LeRobot SmolVLA fallback
        vwe = self.model.model.vlm_with_expert
        return {
            "C1": vwe.vlm.model.vision_model,
            "C2": vwe.vlm.model.text_model.norm,
            "C3": vwe.lm_expert.norm,
        }

    def reset(self) -> None:
        self.model.reset()
        self._chunk_queue.clear()

    def _build_batch(self, observation: Any) -> dict[str, Any]:
        import torch

        img1 = extract_libero_rgb(observation, wrist=False)
        img2 = extract_libero_rgb(observation, wrist=True)
        state = extract_libero_state8(observation)
        lang = str(getattr(observation, "language", "") or "")

        if self._tokenizer is None:
            self._tokenizer = self._find_tokenizer()
        if self._tokenizer is not None:
            ids = self._tokenizer(lang + "\n", add_special_tokens=True, truncation=False)["input_ids"]
            tok_len = len(ids)
            self.last_diagnostics["prompt_token_len"] = int(tok_len)
            self.last_diagnostics["tokenizer_truncated"] = bool(tok_len > self.tokenizer_max_length)

        t1 = torch.from_numpy(img1).permute(2, 0, 1).float().div_(255.0)
        t2 = torch.from_numpy(img2).permute(2, 0, 1).float().div_(255.0)
        st = torch.from_numpy(state).float()
        return {
            "observation.images.image": t1,
            "observation.images.image2": t2,
            "observation.state": st,
            "task": lang,
        }

    def _format_action(self, act_1d: np.ndarray) -> np.ndarray:
        a = np.asarray(act_1d, dtype=np.float32).reshape(-1)[:7].copy()
        if self.flip_gripper_sign:
            a[-1] = -a[-1]
        return np.clip(a, -1.0, 1.0)

    def _unwrap_post(self, out: Any) -> np.ndarray:
        if isinstance(out, Mapping):
            out = out.get("action", next(iter(out.values())))
        if hasattr(out, "detach"):
            return out.detach().float().cpu().numpy()
        return np.asarray(out, dtype=np.float32)

    def predict_chunk(self, observation: Any) -> np.ndarray:
        import torch

        raw_batch = self._build_batch(observation)
        batch = self.preprocessor(raw_batch)
        with torch.inference_mode():
            if hasattr(self.model, "predict_action_chunk"):
                chunk = self.model.predict_action_chunk(batch)  # (1, H, 7)
                chunk_np = []
                h = min(int(chunk.shape[1]), self.replan_horizon)
                for i in range(h):
                    step_a = self.postprocessor(chunk[:, i, :])
                    chunk_np.append(self._format_action(self._unwrap_post(step_a)))
                return np.stack(chunk_np, axis=0)
            step_a = self.postprocessor(self.model.select_action(batch))
            return self._format_action(self._unwrap_post(step_a))[None, :]

    def predict(self, observation: Any) -> np.ndarray:
        if not self._chunk_queue:
            chunk = self.predict_chunk(observation)
            for row in chunk:
                self._chunk_queue.append(row)
        return self._chunk_queue.popleft()

    def close(self) -> None:
        self._chunk_queue.clear()


def create_smolvla_policy(
    checkpoint_path: str = "/data/chenqihang/vla-diag/checkpoints/smolvla_libero",
    **kwargs: Any,
) -> SmolVLALiberoPolicy:
    return SmolVLALiberoPolicy(checkpoint_path=checkpoint_path, **kwargs)


# ---------------------------------------------------------------------------
# 2. OpenVLA-OFT (wraps LIBERO-MOR OpenVLAOFTAdapter + C1/C2/C3 & telemetry)
# ---------------------------------------------------------------------------


class OpenVLAOFTProbePolicy:
    """Wraps LIBERO-MOR ``OpenVLAOFTAdapter`` with ``get_probe_modules()``, ``predict_chunk``, & telemetry."""

    def __init__(
        self,
        checkpoint_path: str | Path,
        *,
        suite: str = "libero_spatial",
        repo_path: str | Path = "/data/chenqihang/vla-diag/repos/openvla-oft",
        device: str = "cuda:0",
        num_open_loop_steps: int = 8,
    ):
        from libero.libero.benchmark.vla_adapters import (  # type: ignore
            OpenVLAOFTAdapter,
            _image_from_observation,
            _libero_state,
        )

        self._image_fn = _image_from_observation
        self._state_fn = _libero_state
        self.adapter = OpenVLAOFTAdapter(
            model_path=str(checkpoint_path),
            suite=suite,
            repo_path=str(repo_path),
            device=device,
            num_open_loop_steps=int(num_open_loop_steps),
        )
        self.name = "OpenVLA-OFT"
        self.replan_horizon = int(num_open_loop_steps)
        tok = getattr(getattr(self.adapter, "processor", None), "tokenizer", None)
        tok_max = int(getattr(tok, "model_max_length", 256) or 256)
        if tok_max > 100_000:
            tok_max = 2048
        self._tokenizer = tok
        self.tokenizer_max_length = tok_max
        unnorm_key = getattr(self.adapter, "unnorm_key", None)
        norm_entry = (getattr(self.adapter.model, "norm_stats", {}) or {}).get(unnorm_key, {})
        self.last_diagnostics: dict[str, Any] = {
            "tokenizer_max_length": tok_max,
            "replan_horizon": self.replan_horizon,
            "norm_stats_ref": str(unnorm_key),
            "zero_norm_shock": compute_zero_norm_shock(norm_entry, "proprio"),
        }

    def get_probe_modules(self) -> dict[str, Any]:
        m = self.adapter.model
        ah = self.adapter.action_head
        c3_mod = getattr(getattr(ah, "model", None), "layer_norm2", None) or getattr(ah, "model", ah)
        c1_mod = getattr(m, "projector", None) or m.vision_backbone
        return {
            "C1": c1_mod,
            "C2": m.language_model.model.norm,
            "C3": c3_mod,
        }

    def reset(self) -> None:
        self.adapter.reset()

    def _audit_lang(self, lang: str) -> None:
        if self._tokenizer is not None:
            prompt = f"In: What action should the robot take to {lang.lower()}?\nOut:"
            ids = self._tokenizer(prompt, add_special_tokens=True, truncation=False)["input_ids"]
            self.last_diagnostics["prompt_token_len"] = int(len(ids))
            self.last_diagnostics["tokenizer_truncated"] = bool(len(ids) > self.tokenizer_max_length)

    def predict_chunk(self, observation: Any) -> np.ndarray:
        self._audit_lang(str(getattr(observation, "language", "") or ""))
        policy_obs = {
            "full_image": self._image_fn(observation, wrist=False),
            "wrist_image": self._image_fn(observation, wrist=True),
            "state": self._state_fn(observation),
        }
        actions = self.adapter._get_action(
            self.adapter.cfg,
            self.adapter.model,
            policy_obs,
            observation.language,
            processor=self.adapter.processor,
            action_head=self.adapter.action_head,
            proprio_projector=self.adapter.proprio_projector,
            noisy_action_projector=self.adapter.noisy_action_projector,
            use_film=self.adapter.cfg.use_film,
        )
        out = []
        for a in list(actions)[: self.replan_horizon]:
            if hasattr(a, "detach"):
                a = a.detach().cpu().numpy()
            arr = np.asarray(a, dtype=np.float32).reshape(-1)[:7]
            arr = self.adapter._normalize_gripper_action(arr, binarize=True)
            arr = self.adapter._invert_gripper_action(arr)
            out.append(np.clip(arr, -1.0, 1.0).astype(np.float32))
        return np.stack(out, axis=0)

    def predict(self, observation: Any) -> np.ndarray:
        self._audit_lang(str(getattr(observation, "language", "") or ""))
        return np.asarray(self.adapter.predict(observation), dtype=np.float32)

    def close(self) -> None:
        self.adapter.reset()


def create_openvla_oft_policy(
    checkpoint_path: str = "/data/chenqihang/vla-diag/checkpoints/openvla-7b-oft-finetuned-libero-spatial-object-goal-10",
    *,
    suite: str = "libero_spatial",
    **kwargs: Any,
) -> OpenVLAOFTProbePolicy:
    return OpenVLAOFTProbePolicy(checkpoint_path=checkpoint_path, suite=suite, **kwargs)


# ---------------------------------------------------------------------------
# 3. PyTorch pi0.5 (PI0Pytorch official torch checkpoint)
# ---------------------------------------------------------------------------


class Pi05TorchProbePolicy:
    """Probe-enabled PyTorch ``pi0.5`` LIBERO adapter exposing ``C1/C2/C3`` & ``predict_chunk``."""

    def __init__(
        self,
        checkpoint_path: str | Path,
        *,
        openpi_src: str | Path = "/data/chenqihang/vla-wam/assets/openpi-215abfb",
        device: str = "cuda:0",
        num_steps: int = 10,
        discrete_state_input: bool = False,
        replan_horizon: int = 5,
    ):
        import torch

        if not hasattr(datetime, "UTC"):
            datetime.UTC = datetime.timezone.utc  # type: ignore[attr-defined]
        openpi_root = Path(openpi_src).resolve()
        for sub in (openpi_root / "src", openpi_root / "packages" / "openpi-client" / "src"):
            if sub.exists() and str(sub) not in sys.path:
                sys.path.insert(0, str(sub))

        from openpi import transforms
        from openpi.models.pi0_config import Pi0Config
        from openpi.models.tokenizer import PaligemmaTokenizer
        from openpi.models_pytorch.pi0_pytorch import PI0Pytorch
        from openpi.policies.libero_policy import LiberoInputs, LiberoOutputs
        from openpi.policies.policy import Policy
        from openpi.shared import normalize
        from safetensors.torch import load_model

        ckpt = Path(checkpoint_path).resolve()
        meta = json.loads((ckpt / "config.json").read_text(encoding="utf-8"))
        cfg = Pi0Config(
            pi05=True,
            discrete_state_input=bool(discrete_state_input),
            dtype=meta.get("precision", "bfloat16"),
            action_dim=int(meta["action_dim"]),
            action_horizon=int(meta["action_horizon"]),
            paligemma_variant=meta["paligemma_variant"],
            action_expert_variant=meta["action_expert_variant"],
            pytorch_compile_mode=None,
        )
        stats = normalize.load(ckpt / "assets" / "physical-intelligence" / "libero")
        model = PI0Pytorch(cfg)
        load_model(model, str(ckpt / "model.safetensors"))
        model.paligemma_with_expert.to_bfloat16_for_selected_params("bfloat16")
        model.requires_grad_(False)
        model.eval()

        self._policy = Policy(
            model,
            transforms=[
                LiberoInputs(cfg.model_type),
                transforms.Normalize(stats, use_quantiles=True),
                transforms.ResizeImages(224, 224),
                transforms.TokenizePrompt(
                    PaligemmaTokenizer(cfg.max_token_len),
                    discrete_state_input=cfg.discrete_state_input,
                ),
                transforms.PadStatesAndActions(cfg.action_dim),
            ],
            output_transforms=[transforms.Unnormalize(stats, use_quantiles=True), LiberoOutputs()],
            sample_kwargs={"num_steps": int(num_steps)},
            is_pytorch=True,
            pytorch_device=device,
        )
        self.model = model
        self.name = "pi0.5"
        self.replan_horizon = int(replan_horizon)
        self._chunk_queue: deque[np.ndarray] = deque()
        self.last_diagnostics: dict[str, Any] = {
            "tokenizer_max_length": int(cfg.max_token_len),
            "replan_horizon": self.replan_horizon,
            "discrete_state_input": bool(discrete_state_input),
            "norm_stats_ref": str(ckpt / "assets" / "physical-intelligence" / "libero" / "norm_stats.json"),
        }

    def get_probe_modules(self) -> dict[str, Any]:
        return resolve_probe_modules(self.model)

    def reset(self) -> None:
        self._chunk_queue.clear()

    def predict_chunk(self, observation: Any) -> np.ndarray:
        import torch

        inputs = {
            "observation/image": extract_libero_rgb(observation, wrist=False),
            "observation/wrist_image": extract_libero_rgb(observation, wrist=True),
            "observation/state": extract_libero_state8(observation),
            "prompt": str(getattr(observation, "language", "") or ""),
        }
        with torch.inference_mode():
            actions = np.asarray(self._policy.infer(inputs)["actions"], dtype=np.float32)
        return np.clip(actions[:, :7], -1.0, 1.0)

    def predict(self, observation: Any) -> np.ndarray:
        if not self._chunk_queue:
            chunk = self.predict_chunk(observation)
            for row in chunk[: self.replan_horizon]:
                self._chunk_queue.append(row)
        return self._chunk_queue.popleft()

    def close(self) -> None:
        self._chunk_queue.clear()


def create_pi05_torch_policy(
    checkpoint_path: str = "/data/chenqihang/vla-wam/assets/pi05_libero_official_torch",
    **kwargs: Any,
) -> Pi05TorchProbePolicy:
    return Pi05TorchProbePolicy(checkpoint_path=checkpoint_path, **kwargs)


# ---------------------------------------------------------------------------
# INTACT-zero (Roboparty/INTACT-zero dual-arm/junhanpro @ 6bed47a) Probe Wrapper
# ---------------------------------------------------------------------------


class INTACTZeroProbePolicy:
    """Layer 3 Tier 3 wrapper around ``INTACTZeroAdapter`` (strictly ``junhanpro @ 6bed47a``).

    Preserves bit-exact closed-loop command feedback (clip + gripper binarization +
    ``observe(cmd)``) even when ``Stage3APolicyWrapper`` (3A-2 ``action_delay``) drives
    chunk scheduling through ``predict_chunk``.
    """

    def __init__(
        self,
        checkpoint_path: str,
        *,
        code_dir: str | None = None,
        device: str = "cuda:0",
        replan_steps: int | None = None,
        swap_rb: bool = False,
        anchor: bool = True,
        weights: str = "model",
        task_id_mode: str = "episode_context",
        policy_name: str | None = None,
        **extra: Any,
    ) -> None:
        from libero.libero.benchmark.models.intact_zero_adapter import INTACTZeroAdapter  # type: ignore

        self._adapter = INTACTZeroAdapter(
            checkpoint_path=checkpoint_path,
            code_dir=code_dir,
            device=device,
            replan_steps=replan_steps,
            swap_rb=swap_rb,
            anchor=anchor,
            weights=weights,
            task_id_mode=task_id_mode,
            policy_name=policy_name,
            **extra,
        )
        self.name = self._adapter.name
        self.supports_torch_hooks = True
        self.uses_proprio = False
        self.uses_language = False

    @property
    def probe_mode(self) -> bool:
        return bool(self._adapter.probe_mode)

    @probe_mode.setter
    def probe_mode(self, enabled: bool) -> None:
        self._adapter.set_probe_mode(bool(enabled))

    @property
    def last_diagnostics(self) -> dict[str, Any]:
        return self._adapter.last_diagnostics

    def set_probe_mode(self, enabled: bool) -> None:
        self._adapter.set_probe_mode(bool(enabled))

    def get_probe_modules(self) -> dict[str, Any] | None:
        return self._adapter.get_probe_modules()

    def set_episode_context(
        self,
        *,
        suite: str | None = None,
        task_id: int | None = None,
        task_name: str | None = None,
        language_instruction: str | None = None,
    ) -> None:
        self._adapter.set_episode_context(
            suite=suite,
            task_id=task_id,
            task_name=task_name,
            language_instruction=language_instruction,
        )

    def reset(self) -> None:
        self._adapter.reset()

    def predict_chunk(self, observation: Any) -> np.ndarray:
        return self._adapter.predict_chunk(observation)

    def postprocess_executed_action(self, action: np.ndarray) -> np.ndarray:
        """Apply official clip + binary gripper + autoregressive ``observe(cmd)`` update."""
        arr = np.asarray(self._adapter._policy.clip(action), dtype=np.float32).copy()
        arr[6] = 1.0 if float(arr[6]) > 0.0 else -1.0
        self._adapter._policy.observe(arr)
        return arr

    def predict(self, observation: Any) -> np.ndarray:
        return self._adapter.predict(observation)

    def close(self) -> None:
        self._adapter.close()


def create_intact_zero_probe_policy(
    checkpoint_path: str,
    **kwargs: Any,
) -> INTACTZeroProbePolicy:
    return INTACTZeroProbePolicy(checkpoint_path=checkpoint_path, **kwargs)

