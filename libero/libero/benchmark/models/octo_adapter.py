"""Octo diffusion-policy adapter hook."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

import numpy as np

from ..vla_adapters import VLAAdapter, VLAObservation, _as_uint8_rgb
from .base import ExternalModelPolicy, ModelDependencyError


def _resize_rgb(image: Any, size: tuple[int, int]) -> np.ndarray:
    """Resize one RGB image at the model boundary without changing env obs."""
    from PIL import Image

    value = Image.fromarray(_as_uint8_rgb(image), mode="RGB")
    return np.ascontiguousarray(np.asarray(value.resize((size[1], size[0]), Image.Resampling.BILINEAR)))


class _OctoBackend(VLAAdapter):
    """Official OctoModel wrapper using a two-frame receding-horizon window."""

    def __init__(
        self,
        checkpoint: str,
        *,
        repo_path: str | None = None,
        seed: int = 0,
        action_horizon: int = 4,
        **_: Any,
    ) -> None:
        checkpoint_path = Path(checkpoint).expanduser()
        if not checkpoint_path.is_dir() or not (checkpoint_path / "config.json").exists():
            raise ModelDependencyError(
                "Octo", f"checkpoint directory is missing config.json: {checkpoint_path}", code="checkpoint_error"
            )
        root = str(Path(repo_path).expanduser()) if repo_path else (os.getenv("OCTO_ROOT") or str(Path(__file__).resolve().parents[4] / "third_party/octo"))
        if root and os.path.isdir(root) and root not in sys.path:
            sys.path.insert(0, root)
        try:
            import jax

            # Octo imports TensorFlow transitively. Initialize JAX first so
            # TensorFlow cannot claim incompatible CUDA libraries in-process.
            jax.devices()
            from octo.model.octo_model import OctoModel
        except Exception as exc:
            raise ModelDependencyError(
                "Octo", f"Octo/JAX import failed: {exc}", code="missing_dependency"
            ) from exc
        self._jax = jax
        self.model = OctoModel.load_pretrained(str(checkpoint_path))
        self.rng = jax.random.PRNGKey(int(seed))
        self.action_horizon = max(1, int(action_horizon))
        self._history: list[dict[str, np.ndarray]] = []
        self._task_language: str | None = None
        self._actions: list[np.ndarray] = []

    def reset(self) -> None:
        self._history.clear()
        self._task_language = None
        self._actions.clear()

    def _observation(self, observation: VLAObservation) -> dict[str, np.ndarray]:
        primary = observation.images.get("agentview_image")
        if primary is None:
            primary = observation.images.get("full_image")
        if primary is None:
            primary = next(iter(observation.images.values()))
        wrist = observation.images.get("robot0_eye_in_hand_image")
        if wrist is None:
            wrist = observation.images.get("wrist_image", primary)
        frame = {
            "image_primary": _resize_rgb(primary, (256, 256)),
            "image_wrist": _resize_rgb(wrist, (128, 128)),
        }
        self._history.append(frame)
        self._history = self._history[-2:]
        if len(self._history) == 1:
            frames = [self._history[0], self._history[0]]
            timestep_pad_mask = np.asarray([[False, True]], dtype=bool)
        else:
            frames = list(self._history)
            timestep_pad_mask = np.asarray([[True, True]], dtype=bool)
        return {
            "image_primary": np.stack([x["image_primary"] for x in frames], axis=0)[None],
            "image_wrist": np.stack([x["image_wrist"] for x in frames], axis=0)[None],
            "timestep_pad_mask": timestep_pad_mask,
        }

    def predict(self, observation: VLAObservation) -> np.ndarray:
        if not self._actions:
            obs = self._observation(observation)
            language = str(observation.language)
            if language != self._task_language:
                self._task_language = language
            tasks = self.model.create_tasks(texts=[language])
            self.rng, sample_rng = self._jax.random.split(self.rng)
            actions = self.model.sample_actions(
                obs,
                tasks,
                timestep_pad_mask=obs["timestep_pad_mask"],
                rng=sample_rng,
                argmax=True,
            )
            actions = np.asarray(self._jax.device_get(actions), dtype=np.float32)
            if actions.ndim == 4:
                actions = actions[0, 0]
            elif actions.ndim == 3:
                actions = actions[0]
            if actions.ndim != 2 or actions.shape[-1] < 7:
                raise ValueError(f"Octo returned malformed action chunk shape {actions.shape}")
            for action in actions[: self.action_horizon]:
                self._actions.append(np.clip(action[:7], -1.0, 1.0).astype(np.float32))
        if not self._actions:
            raise ValueError("Octo returned an empty action chunk")
        return self._actions.pop(0)

    def close(self) -> None:
        self._actions.clear()
        self._history.clear()
        self.model = None


class OctoPolicy(ExternalModelPolicy):
    model_id = "octo"
    model_type = "octo"
    family = "diffusion_policy"
    default_frequency_hz = 10
    image_shape = "HWC RGB (Octo adapter preprocessing)"

    def __init__(self, **kwargs: Any):
        super().__init__(**kwargs)
        self.name = self.policy_name or "Octo"

    def _build_backend(self) -> VLAAdapter:
        if self.adapter_target:
            return self._build_external_backend()
        if self.checkpoint is None:
            raise ModelDependencyError(self.name, "checkpoint is required", code="missing_checkpoint")
        return _OctoBackend(self.checkpoint, **self.adapter_kwargs)


__all__ = ["OctoPolicy"]
