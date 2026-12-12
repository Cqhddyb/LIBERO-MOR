"""INTACT-zero (Roboparty/INTACT-zero dual-arm/junhanpro @ 6bed47a) LIBERO adapter.

Follows the official ``eval_libero_rpwam.py`` closed-loop protocol bit-for-bit:
- Strictly enforces ``junhanpro`` code directory (rejects ``junhanplus``).
- Loads checkpoints via ``junhanpro/Libero/{TD,MD}/policy.py`` ``Policy(..., strict=True)``.
- Preprocesses dual cameras: ``agentview`` rotated 180 deg (``[::-1, ::-1]``),
  ``eye_in_hand`` unrotated, RGB order (optional ``swap_rb=True`` reverses channels).
- Maintains 7-D command feedback (``policy.reset(DUMMY)``, ``policy.observe(action)``
  after clipping to training bounds and binarizing gripper ``> 0 -> +1.0 else -1.0``).
- Resolves LIBERO closed-set 40-task key ``<suite>/<task_name>`` via
  ``set_episode_context(...)`` with exact normalized language fallback.
- Exposes Layer 3 Tier 3 white-box probe interface (``probe_mode``, ``set_probe_mode``,
  ``get_probe_modules() -> {"C1", "C2", "C3"}``) for ``UnifiedProbeDriver``.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Mapping
import os
from pathlib import Path
import re
import sys
from typing import Any

import numpy as np

from ..vla_adapters import VLAAdapter, VLAObservation


DUMMY_LIBERO_ACTION = np.array([0.0, 0.0, 0.0, 0.0, 0.0, 0.0, -1.0], dtype=np.float32)
_SCENE_PREFIX_RE = re.compile(r"^(?:[A-Z0-9]+_)+")


def _normalize_text(text: str) -> str:
    return " ".join(str(text or "").strip().lower().replace("_", " ").split())


def _language_from_task_key(task_key: str) -> str:
    """Derive canonical LIBERO language text from ``<suite>/<task_name>``."""
    raw = str(task_key).split("/", 1)[-1]
    stripped = _SCENE_PREFIX_RE.sub("", raw)
    return _normalize_text(stripped)


def _validate_junhanpro_code_dir(code_dir: str | os.PathLike[str] | None) -> Path:
    raw = code_dir or os.environ.get("INTACT_ZERO_CODE_DIR")
    if not raw:
        raise ValueError(
            "INTACTZeroAdapter requires code_dir pointing to "
            "Roboparty/INTACT-zero dual-arm/junhanpro/Libero/{TD,MD} "
            "(or set INTACT_ZERO_CODE_DIR)."
        )
    resolved = Path(raw).expanduser().resolve()
    parts_lower = [part.lower() for part in resolved.parts]
    if any("junhanplus" in part for part in parts_lower):
        raise ValueError(
            f"Refusing junhanplus code_dir={resolved}: INTACT-zero MUST strictly "
            "use Roboparty/INTACT-zero dual-arm/junhanpro @ 6bed47a."
        )
    if not any("junhanpro" in part for part in parts_lower):
        raise ValueError(
            f"INTACT-zero code_dir must reside under junhanpro/ (got {resolved})."
        )
    if not (resolved / "policy.py").is_file() or not (resolved / "model.py").is_file():
        raise FileNotFoundError(
            f"INTACT-zero junhanpro code_dir is missing policy.py/model.py: {resolved}"
        )
    return resolved


def _extract_camera(observation: VLAObservation, candidates: tuple[str, ...], label: str) -> np.ndarray:
    for source in (observation.raw, observation.images):
        if not isinstance(source, Mapping):
            continue
        for key in candidates:
            value = source.get(key)
            if isinstance(value, np.ndarray) and value.ndim == 3:
                return value
    raise KeyError(
        f"INTACTZeroAdapter could not find {label} image; tried keys {candidates}"
    )


class INTACTZeroAdapter(VLAAdapter):
    """VLA-Diag v2.0 adapter for ``INTACT-zero`` (``junhanpro @ 6bed47a``)."""

    def __init__(
        self,
        checkpoint_path: str,
        *,
        code_dir: str | os.PathLike[str] | None = None,
        device: str | None = None,
        replan_steps: int | None = None,
        swap_rb: bool = False,
        anchor: bool = True,
        weights: str = "model",
        task_id_mode: str = "episode_context",
        policy_name: str | None = None,
        **_: Any,
    ) -> None:
        if task_id_mode not in {"episode_context", "language_lookup"}:
            raise ValueError(
                f"task_id_mode must be 'episode_context' or 'language_lookup', got {task_id_mode!r}"
            )
        ckpt = Path(checkpoint_path).expanduser().resolve()
        if not ckpt.is_file():
            raise FileNotFoundError(f"INTACT-zero checkpoint not found: {ckpt}")
        self.checkpoint_path = str(ckpt)
        self.code_dir = _validate_junhanpro_code_dir(code_dir)
        self.swap_rb = bool(swap_rb)
        self.anchor = bool(anchor)
        self.weights = str(weights)
        self.task_id_mode = str(task_id_mode)
        self.name = str(policy_name or f"intact_zero_{ckpt.stem}")

        prev_bench = os.environ.setdefault("RPWAM_BENCH", "libero")
        if prev_bench != "libero":
            raise RuntimeError(
                f"RPWAM_BENCH is set to {prev_bench!r}, expected 'libero' for LIBERO evaluation"
            )
        code_str = str(self.code_dir)
        if code_str not in sys.path:
            sys.path.insert(0, code_str)

        import torch
        from policy import Policy as JunhanproPolicy  # type: ignore[import-not-found]

        resolved_device = str(device or ("cuda:0" if torch.cuda.is_available() else "cpu"))
        self.device = resolved_device
        self._policy = JunhanproPolicy(
            self.checkpoint_path,
            device=self.device,
            weights=self.weights,
            anchor=self.anchor,
        )
        self._horizon = int(self._policy.spec.HORIZON)
        self._execute = int(self._policy.spec.EXECUTE)
        if replan_steps is None:
            self.replan_steps = self._execute
        else:
            req = int(replan_steps)
            if not 1 <= req <= self._horizon:
                raise ValueError(
                    f"replan_steps must be in [1, {self._horizon}], got {req}"
                )
            self.replan_steps = req

        self._queue: deque[np.ndarray] = deque()
        self._episode_context: dict[str, Any] = {}
        self._lang_to_key: dict[str, str] = {}
        self._task_name_to_key: dict[str, str] = {}
        for task_key in self._policy.tasks:
            lang_norm = _language_from_task_key(task_key)
            if lang_norm and lang_norm not in self._lang_to_key:
                self._lang_to_key[lang_norm] = task_key
            short_name = str(task_key).split("/", 1)[-1]
            self._task_name_to_key[short_name] = task_key

        # Layer 3 Tier 3 (intact_cuda_graph) probe interface
        self.probe_mode: bool = False
        self.supports_torch_hooks: bool = True

        cfg = dict(getattr(self._policy, "cfg", {}) or {})
        self.last_diagnostics: dict[str, Any] = {
            "model_family": "intact_zero",
            "upstream_commit": "dual-arm:junhanpro@6bed47a",
            "code_dir": str(self.code_dir),
            "checkpoint_path": self.checkpoint_path,
            "checkpoint_run": str(cfg.get("run", "")),
            "actor": str(cfg.get("actor", "")),
            "visual_ablation": str(cfg.get("visual_ablation", "")),
            "augment": cfg.get("augment"),
            "wz_mode": str(cfg.get("wz_mode", "free")),
            "chunk_horizon": self._horizon,
            "replan_horizon": self.replan_steps,
            "uses_proprio": False,
            "uses_language": False,
            "task_id_mode": self.task_id_mode,
            "tokenizer_max_length": None,
            "prompt_token_len": None,
            "tokenizer_truncated": None,
            "norm_stats_ref": f"{ckpt.name}#normalization",
            "probe_mode": self.probe_mode,
        }
        self.reset()

    def set_probe_mode(self, enabled: bool) -> None:
        """Toggle Layer 3 Tier 3 eager probe mode for UnifiedProbeDriver."""
        self.probe_mode = bool(enabled)
        self.last_diagnostics["probe_mode"] = self.probe_mode

    def get_probe_modules(self) -> dict[str, Any] | None:
        model = getattr(self._policy, "model", None)
        if model is None:
            return None
        modules: dict[str, Any] = {}
        if hasattr(model, "encoder"):
            modules["C1"] = model.encoder
        predictor = getattr(model, "predictor", None)
        if predictor is not None:
            modules["C2"] = getattr(predictor, "norm", predictor)
        actor = getattr(model, "actor", None)
        if actor is not None:
            modules["C3"] = getattr(actor, "trunk", actor)
        return modules or None

    def set_episode_context(
        self,
        *,
        suite: str | None = None,
        task_id: int | None = None,
        task_name: str | None = None,
        language_instruction: str | None = None,
    ) -> None:
        self._episode_context = {
            "suite": suite,
            "task_id": task_id,
            "task_name": task_name,
            "language_instruction": language_instruction,
        }

    def reset(self) -> None:
        self._queue.clear()
        self._policy.reset(DUMMY_LIBERO_ACTION.copy())

    def _resolve_task_key(self, language: str) -> str:
        if not getattr(self._policy.model, "tasked", False):
            return ""
        if self.task_id_mode == "episode_context":
            suite = self._episode_context.get("suite")
            task_name = self._episode_context.get("task_name")
            if suite and task_name:
                candidate = f"{suite}/{task_name}"
                if candidate in self._policy.tasks:
                    return candidate
            if task_name and str(task_name) in self._task_name_to_key:
                return self._task_name_to_key[str(task_name)]
            ctx_lang = self._episode_context.get("language_instruction")
            if ctx_lang:
                norm_ctx = _normalize_text(str(ctx_lang))
                if norm_ctx in self._lang_to_key:
                    return self._lang_to_key[norm_ctx]

        norm_lang = _normalize_text(language)
        if norm_lang in self._lang_to_key:
            return self._lang_to_key[norm_lang]
        if language in self._policy.tasks:
            return language
        raise KeyError(
            f"INTACTZeroAdapter could not resolve LIBERO task key for "
            f"context={self._episode_context!r}, language={language!r}"
        )

    def _prepare_images(self, observation: VLAObservation) -> dict[str, np.ndarray]:
        agentview = _extract_camera(
            observation, ("agentview_image", "agentview", "rgb"), "agentview"
        )
        eye_in_hand = _extract_camera(
            observation,
            ("robot0_eye_in_hand_image", "eye_in_hand", "wrist_rgb"),
            "eye_in_hand",
        )
        # Official eval_libero_rpwam.py orientation: agentview rotated 180 deg,
        # eye_in_hand unrotated.
        images = {
            "agentview": np.ascontiguousarray(agentview[::-1, ::-1]),
            "eye_in_hand": np.ascontiguousarray(eye_in_hand),
        }
        if self.swap_rb:
            images = {k: np.ascontiguousarray(v[..., ::-1]) for k, v in images.items()}
        return images

    def predict_chunk(self, observation: VLAObservation) -> np.ndarray:
        """Stateless full-chunk forward pass (preserves action queue for Layer 3 probes)."""
        images = self._prepare_images(observation)
        task_key = self._resolve_task_key(observation.language)
        plan = self._policy.predict(images, task_key or None)
        plan_arr = np.asarray(plan, dtype=np.float32)
        if plan_arr.ndim != 2 or plan_arr.shape[-1] != 7:
            raise ValueError(
                f"INTACT-zero returned malformed action plan shape {plan_arr.shape}"
            )
        self.last_diagnostics["task_key"] = task_key
        self.last_diagnostics["replan_horizon"] = self.replan_steps
        return plan_arr

    def predict(self, observation: VLAObservation) -> np.ndarray:
        if not self._queue:
            plan_arr = self.predict_chunk(observation)
            for step_action in plan_arr[: self.replan_steps]:
                self._queue.append(np.asarray(step_action, dtype=np.float32).copy())
        action = np.asarray(self._policy.clip(self._queue.popleft()), dtype=np.float32).copy()
        action[6] = 1.0 if float(action[6]) > 0.0 else -1.0
        self._policy.observe(action)
        return action

    def close(self) -> None:
        self._queue.clear()
        self._policy = None


def create_intact_zero_policy(**kwargs: Any) -> INTACTZeroAdapter:
    """Factory entrypoint compatible with ``ExternalCheckpointPolicy`` and Layer 3."""
    checkpoint = (
        kwargs.pop("checkpoint_path", None)
        or kwargs.pop("model_path", None)
        or kwargs.pop("checkpoint", None)
    )
    if not checkpoint:
        raise ValueError("create_intact_zero_policy requires checkpoint_path=")
    return INTACTZeroAdapter(str(checkpoint), **kwargs)


__all__ = [
    "DUMMY_LIBERO_ACTION",
    "INTACTZeroAdapter",
    "create_intact_zero_policy",
]
