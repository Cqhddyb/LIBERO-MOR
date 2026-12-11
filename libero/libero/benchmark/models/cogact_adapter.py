"""CogACT continuous-action adapter hook."""

from __future__ import annotations

import os
import json
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

from ..vla_adapters import VLAAdapter, VLAObservation, _image_from_observation
from .base import ExternalModelPolicy, ModelDependencyError


def _cogact_action_to_libero(
    action: np.ndarray, *, clip_continuous: bool = True,
) -> np.ndarray:
    """Convert CogACT/OXE gripper semantics to LIBERO semantics.

    ``clip_continuous=True`` is retained for backwards compatibility with the
    original benchmark adapter.  Dexbotic's official LIBERO rollout only
    binarizes/inverts the gripper after denormalization; the audit can request
    that exact conversion with ``clip_continuous=False``.
    """

    value = np.asarray(action, dtype=np.float32)[:7].copy()
    if value.shape != (7,) or not np.all(np.isfinite(value)):
        raise ValueError(f"invalid CogACT action: {value.shape}")
    if clip_continuous:
        value = np.clip(value, -1.0, 1.0)
    value[-1] = -1.0 if value[-1] >= 0.5 else 1.0
    return value


def _oxe_action_to_libero(action: np.ndarray) -> np.ndarray:
    """Map OXE metres/Euler deltas to the standard LIBERO OSC input scale.

    The Base checkpoint has no LIBERO normalization statistics. Use its
    selected OXE statistics, then invert OSC's 0.05 m / 0.5 rad scaling.
    This is an explicit zero-shot embodiment transfer, not LIBERO fine-tuning.
    """
    from scipy.spatial.transform import Rotation

    value = np.asarray(action, dtype=np.float64).copy()
    if value.shape != (7,) or not np.all(np.isfinite(value)):
        raise ValueError(f"invalid CogACT OXE action: {value}")
    value[:3] /= 0.05
    value[3:6] = Rotation.from_euler("xyz", value[3:6]).as_rotvec() / 0.5
    return _cogact_action_to_libero(value)


class _CogACTBackend(VLAAdapter):
    """Official CogACT ``load_vla``/``predict_action`` wrapper."""

    def __init__(
        self,
        checkpoint: str,
        *,
        repo_path: str | None = None,
        device: str = "cuda:0",
        action_model_type: str = "DiT-B",
        future_action_window_size: int = 15,
        replan_steps: int = 1,
        cfg_scale: float = 1.5,
        use_ddim: bool = True,
        num_ddim_steps: int = 10,
        unnorm_key: str = "fractal20220817_data",
        bfloat16: bool = True,
        **_: Any,
    ) -> None:
        checkpoint_path = Path(checkpoint).expanduser()
        if checkpoint_path.is_dir():
            candidates = sorted((checkpoint_path / "checkpoints").glob("*.pt"))
            if len(candidates) != 1:
                raise ModelDependencyError(
                    "CogACT", f"expected one checkpoint under {checkpoint_path / 'checkpoints'}", code="checkpoint_error"
                )
            checkpoint_path = candidates[0]
        if not checkpoint_path.is_file():
            raise ModelDependencyError("CogACT", f"checkpoint not found: {checkpoint_path}", code="checkpoint_error")
        root = str(Path(repo_path).expanduser()) if repo_path else (os.getenv("COGACT_ROOT") or str(Path(__file__).resolve().parents[4] / "third_party/CogACT"))
        if root and os.path.isdir(root) and root not in sys.path:
            sys.path.insert(0, root)
        # Keep the benchmark runtime's CUDA-compatible PyTorch / torchvision,
        # then expose CogACT's pinned Transformers, timm, and prismatic stack.
        # The standalone CogACT environment may use a newer CUDA build than
        # the host driver, while the shared evaluator runtime is compatible.
        try:
            import torch
            import torchvision  # noqa: F401
            import accelerate  # noqa: F401
        except Exception as exc:
            raise ModelDependencyError(
                "CogACT", f"PyTorch runtime import failed: {exc}", code="missing_dependency"
            ) from exc
        cogact_site = os.getenv("COGACT_SITE_PACKAGES", "")
        if os.path.isdir(os.path.join(cogact_site, "prismatic")):
            if cogact_site in sys.path:
                sys.path.remove(cogact_site)
            sys.path.insert(1 if sys.path and sys.path[0] == root else 0, cogact_site)
        sys.meta_path[:] = [
            finder for finder in sys.meta_path
            if "openvla_oft" not in (getattr(finder, "__class__", type(finder)).__module__ or "")
        ]
        for module_name in list(sys.modules):
            if module_name in {"transformers", "huggingface_hub", "timm"} or module_name.startswith(
                ("transformers.", "huggingface_hub.", "timm.")
            ):
                sys.modules.pop(module_name, None)
        try:
            from vla import load_vla
        except Exception as exc:
            raise ModelDependencyError(
                "CogACT", f"CogACT dependency import failed: {exc}", code="missing_dependency"
            ) from exc
        self.device = str(device)
        self.replan_steps = max(1, int(replan_steps))
        self.cfg_scale = float(cfg_scale)
        self.use_ddim = bool(use_ddim)
        self.num_ddim_steps = int(num_ddim_steps)
        self.unnorm_key = str(unnorm_key)
        self._actions: list[np.ndarray] = []
        try:
            # CogACT stores the Llama-2 weights in its own checkpoint but the
            # gated upstream base repository is not present on this server.
            # Reuse only the locally available tokenizer and materialize a
            # standard Llama-2 7B config for the empty backbone constructor.
            llama_source = Path(
                os.getenv("COGACT_LLAMA_BASE", str(Path(__file__).resolve().parents[4] / "models/openvla-7b"))
            )
            if llama_source.is_dir():
                llama_dir = Path(tempfile.gettempdir()) / "mrb_cogact_llama2_7b"
                llama_dir.mkdir(parents=True, exist_ok=True)
                config_path = llama_dir / "config.json"
                if not config_path.exists():
                    from transformers import LlamaConfig

                    LlamaConfig(
                        vocab_size=32064,
                        hidden_size=4096,
                        intermediate_size=11008,
                        num_hidden_layers=32,
                        num_attention_heads=32,
                        num_key_value_heads=32,
                        max_position_embeddings=4096,
                        rms_norm_eps=1e-5,
                        rope_theta=10000.0,
                        torch_dtype="bfloat16",
                    ).to_json_file(config_path)
                for name in (
                    "tokenizer.json",
                    "tokenizer.model",
                    "tokenizer_config.json",
                    "special_tokens_map.json",
                    "added_tokens.json",
                ):
                    source = llama_source / name
                    target = llama_dir / name
                    if source.exists() and not target.exists():
                        shutil.copyfile(source, target)
                from prismatic.models.backbones.llm.llama2 import LLAMA2_MODELS

                LLAMA2_MODELS["llama2-7b-pure"]["hf_hub_path"] = str(llama_dir)
            self.model = load_vla(
                str(checkpoint_path),
                load_for_training=False,
                action_model_type=str(action_model_type),
                future_action_window_size=int(future_action_window_size),
            )
            if bfloat16 and hasattr(self.model, "vlm"):
                self.model.vlm = self.model.vlm.to(torch.bfloat16)
            self.model.to(self.device).eval()
        except ModelDependencyError:
            raise
        except Exception as exc:
            raise ModelDependencyError("CogACT", f"checkpoint loading failed: {exc}", code="checkpoint_error") from exc

    def reset(self) -> None:
        self._actions.clear()

    def predict(self, observation: VLAObservation) -> np.ndarray:
        if not self._actions:
            image = _image_from_observation(observation)
            from PIL import Image

            image = Image.fromarray(image, mode="RGB")
            try:
                unnormalized, _ = self.model.predict_action(
                    image,
                    str(observation.language),
                    unnorm_key=self.unnorm_key,
                    cfg_scale=self.cfg_scale,
                    use_ddim=self.use_ddim,
                    num_ddim_steps=self.num_ddim_steps,
                    do_sample=False,
                )
            except Exception as exc:
                raise RuntimeError(f"CogACT predict_action failed: {exc}") from exc
            actions = np.asarray(unnormalized, dtype=np.float32)
            if actions.ndim == 3:
                actions = actions[0]
            if actions.ndim == 1:
                actions = actions[None, :]
            if actions.ndim != 2 or actions.shape[-1] < 7:
                raise ValueError(f"CogACT returned malformed action chunk shape {actions.shape}")
            for action in actions[: self.replan_steps]:
                # CogACT's OXE action convention is 0=close, 1=open. LIBERO
                # expects +1=close, -1=open, matching the official OpenVLA /
                # UniVLA LIBERO evaluation conversion.
                self._actions.append(_oxe_action_to_libero(action))
        if not self._actions:
            raise ValueError("CogACT returned an empty action chunk")
        return self._actions.pop(0)

    def close(self) -> None:
        self._actions.clear()
        self.model = None


class CogACTPolicy(ExternalModelPolicy):
    model_id = "cogact"
    model_type = "cogact"
    family = "continuous_vla"
    default_frequency_hz = 20
    image_shape = "HWC RGB (CogACT adapter preprocessing)"

    def __init__(self, **kwargs: Any):
        super().__init__(**kwargs)
        self.name = self.policy_name or "CogACT"

    def _build_backend(self) -> VLAAdapter:
        if self.adapter_target:
            return self._build_external_backend()
        if self.checkpoint is None:
            raise ModelDependencyError(self.name, "checkpoint is required", code="missing_checkpoint")
        config = Path(self.checkpoint) / "config.json"
        if config.is_file() and json.loads(config.read_text()).get("model_type") == "dexbotic_cogact":
            from .dexbotic_cogact_adapter import DexboticCogACTBackend

            return DexboticCogACTBackend(self.checkpoint, **self.adapter_kwargs)
        return _CogACTBackend(self.checkpoint, **self.adapter_kwargs)


__all__ = ["CogACTPolicy"]
