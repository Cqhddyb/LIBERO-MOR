"""UniVLA robot-foundation-model adapter hook."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

import numpy as np

from ..vla_adapters import VLAAdapter, VLAObservation, _as_uint8_rgb
from ..vla_policy import PolicyPredictionFailure
from .base import ExternalModelPolicy, ModelDependencyError


class _UniVLABackend(VLAAdapter):
    """Official UniVLA latent-action model plus its published action decoder."""

    def __init__(
        self,
        checkpoint: str,
        *,
        repo_path: str | None = None,
        device: str = "cuda:0",
        suite: str = "libero_10",
        decoder_window: int = 12,
        unnorm_key: str | None = None,
        **_: Any,
    ) -> None:
        root = str(Path(repo_path).expanduser()) if repo_path else (os.getenv("UNIVLA_ROOT") or str(Path(__file__).resolve().parents[4] / "third_party/UniVLA"))
        if not root or not os.path.isdir(root):
            raise ModelDependencyError("UniVLA", f"source root not found: {root}", code="missing_dependency")
        if root not in sys.path:
            sys.path.insert(0, root)
        import importlib.machinery
        import types
        import transformers as _preload_tf_check  # noqa: F401

        class _OptionalTrainStub(type):
            def __getattr__(cls, _name: str) -> "_OptionalTrainStub":
                return cls

            def __call__(cls, *_a: Any, **_kw: Any) -> "_OptionalTrainStub":
                return cls

            def __getitem__(cls, _key: Any) -> "_OptionalTrainStub":
                return cls

            def __iter__(cls):
                return iter(())

        class _OptionalStubType(metaclass=_OptionalTrainStub):
            pass

        _stub_singleton = _OptionalStubType
        for _stub_mod in (
            "dlimp",
            "dlimp.dataset",
            "tensorflow",
            "tensorflow_datasets",
            "tensorflow_graphics",
            "tensorflow_graphics.geometry",
            "tensorflow_graphics.geometry.transformation",
            "tensorflow_graphics.geometry.transformation.rotation_matrix_3d",
            "wandb",
        ):
            if _stub_mod not in sys.modules:
                _m = types.ModuleType(_stub_mod)
                _m.__file__ = "/stub/" + _stub_mod.replace(".", "/") + ".py"
                _m.__spec__ = importlib.machinery.ModuleSpec(_stub_mod, None)
                _m.__getattr__ = lambda name, _s=_stub_singleton: (
                    (_ for _ in ()).throw(AttributeError(name)) if name.startswith("__") else _s
                )
                sys.modules[_stub_mod] = _m
        checkpoint_path = Path(checkpoint).expanduser()
        if checkpoint_path.is_dir() and (checkpoint_path / "config.json").exists():
            model_path = checkpoint_path
        elif checkpoint_path.is_dir():
            model_path = checkpoint_path / f"univla-{str(suite).lower().replace('_', '-') }"
        else:
            model_path = checkpoint_path
        if not model_path.is_dir() or not (model_path / "config.json").exists():
            raise ModelDependencyError("UniVLA", f"checkpoint directory not found: {model_path}", code="checkpoint_error")
        decoder_path = model_path / "action_decoder.pt"
        if not decoder_path.is_file():
            raise ModelDependencyError("UniVLA", f"action decoder not found: {decoder_path}", code="checkpoint_error")
        try:
            from io import BytesIO
            from PIL import Image as _PILImage
            import torch
            import torch.nn as nn
            from transformers import AutoConfig, AutoImageProcessor, AutoModelForVision2Seq, AutoProcessor
            from prismatic.extern.hf.configuration_prismatic import OpenVLAConfig
            from prismatic.extern.hf.modeling_prismatic import OpenVLAForActionPrediction
            from prismatic.extern.hf.processing_prismatic import PrismaticImageProcessor, PrismaticProcessor
            from prismatic.models.policy.transformer_utils import MAPBlock
        except ImportError as exc:
            if "huggingface-hub" not in str(exc):
                raise ModelDependencyError(
                    "UniVLA", f"UniVLA dependency import failed: {exc}", code="missing_dependency"
                ) from exc
            import importlib.metadata as metadata

            original_version = metadata.version
            metadata.version = lambda package: (
                "0.23.4" if package == "huggingface-hub" else original_version(package)
            )
            try:
                for module_name in list(sys.modules):
                    if module_name == "transformers" or module_name.startswith("transformers."):
                        sys.modules.pop(module_name, None)
                from io import BytesIO
                from PIL import Image as _PILImage
                import torch
                import torch.nn as nn
                from transformers import AutoConfig, AutoImageProcessor, AutoModelForVision2Seq, AutoProcessor
                from prismatic.extern.hf.configuration_prismatic import OpenVLAConfig
                from prismatic.extern.hf.modeling_prismatic import OpenVLAForActionPrediction
                from prismatic.extern.hf.processing_prismatic import PrismaticImageProcessor, PrismaticProcessor
                from prismatic.models.policy.transformer_utils import MAPBlock
            except Exception as retry_exc:
                raise ModelDependencyError(
                    "UniVLA", f"UniVLA dependency import failed: {retry_exc}", code="missing_dependency"
                ) from retry_exc
            finally:
                metadata.version = original_version
        except Exception as exc:
            raise ModelDependencyError(
                "UniVLA", f"UniVLA dependency import failed: {exc}", code="missing_dependency"
            ) from exc

        def _pure_get_libero_image(obs_raw: dict[str, Any], resize_size: int | tuple[int, int]) -> np.ndarray:
            if isinstance(resize_size, int):
                resize_size = (resize_size, resize_size)
            arr = _as_uint8_rgb(obs_raw["agentview_image"])[::-1, ::-1]
            buf = BytesIO()
            _PILImage.fromarray(arr, mode="RGB").save(buf, format="JPEG", quality=95)
            buf.seek(0)
            dec = _PILImage.open(buf).convert("RGB").resize((int(resize_size[1]), int(resize_size[0])), _PILImage.Resampling.LANCZOS)
            return np.asarray(dec, dtype=np.uint8)

        class _ActionDecoderHead(nn.Module):
            def __init__(self, window_size: int = 5) -> None:
                super().__init__()
                self.latent_action_pool = MAPBlock(n_latents=1, vis_dim=4096, embed_dim=512, n_heads=8)
                self.visual_pool = MAPBlock(n_latents=1, vis_dim=4096, embed_dim=512, n_heads=8)
                self.proj = nn.Sequential(nn.Linear(512, 7 * window_size), nn.Tanh())

            def forward(self, latent_action_tokens: Any, visual_embed: Any) -> Any:
                latent_action_tokens = latent_action_tokens[:, -4:]
                visual_embed = self.visual_pool(visual_embed)
                return self.proj(self.latent_action_pool(latent_action_tokens, init_embed=visual_embed))

        class _ActionDecoder(nn.Module):
            def __init__(self, window_size: int = 5) -> None:
                super().__init__()
                self.net = _ActionDecoderHead(window_size=window_size)
                self.temporal_size = int(window_size)
                self.temporal_mask = torch.flip(
                    torch.triu(torch.ones(self.temporal_size, self.temporal_size, dtype=torch.bool)), dims=[1]
                ).numpy()
                self.action_buffer = np.zeros((self.temporal_mask.shape[0], self.temporal_mask.shape[0], 7))
                self.action_buffer_mask = np.zeros((self.temporal_mask.shape[0], self.temporal_mask.shape[0]), dtype=np.bool_)
                self.temporal_weights = np.array([np.exp(-0.1 * i) for i in range(self.temporal_size)])[:, None]

            def reset(self) -> None:
                self.action_buffer = np.zeros((self.temporal_mask.shape[0], self.temporal_mask.shape[0], 7))
                self.action_buffer_mask = np.zeros((self.temporal_mask.shape[0], self.temporal_mask.shape[0]), dtype=np.bool_)

            def forward(self, latent_actions: Any, visual_embed: Any, mask: Any, action_low: Any, action_high: Any) -> np.ndarray:
                pred_action = self.net(latent_actions.to(torch.float), visual_embed.to(torch.float)).reshape(-1, self.temporal_size, 7)
                pred_action = np.array(pred_action.tolist())
                self.action_buffer[1:, :, :] = self.action_buffer[:-1, :, :]
                self.action_buffer_mask[1:, :] = self.action_buffer_mask[:-1, :]
                self.action_buffer[:, :-1, :] = self.action_buffer[:, 1:, :]
                self.action_buffer_mask[:, :-1] = self.action_buffer_mask[:, 1:]
                self.action_buffer_mask = self.action_buffer_mask * self.temporal_mask
                self.action_buffer[0] = pred_action
                self.action_buffer_mask[0] = np.array([True] * self.temporal_mask.shape[0], dtype=np.bool_)
                action_prediction = np.sum(
                    self.action_buffer[:, 0, :] * self.action_buffer_mask[:, 0:1] * self.temporal_weights, axis=0
                ) / np.sum(self.action_buffer_mask[:, 0:1] * self.temporal_weights)
                return np.where(mask, 0.5 * (action_prediction + 1) * (action_high - action_low) + action_low, action_prediction)

        self.device = str(device)
        self.unnorm_key = str(unnorm_key or suite)
        self._get_libero_image = _pure_get_libero_image
        self.decoder = _ActionDecoder(window_size=int(decoder_window))
        try:
            self.decoder.net.load_state_dict(torch.load(str(decoder_path), map_location="cpu"))
            self.decoder.eval().to(self.device)
            for register in (
                lambda: AutoConfig.register("openvla", OpenVLAConfig),
                lambda: AutoImageProcessor.register(OpenVLAConfig, PrismaticImageProcessor),
                lambda: AutoProcessor.register(OpenVLAConfig, PrismaticProcessor),
                lambda: AutoModelForVision2Seq.register(OpenVLAConfig, OpenVLAForActionPrediction),
            ):
                try:
                    register()
                except ValueError:
                    pass
            try:
                import flash_attn as _fa  # noqa: F401

                _univla_attn_impl = "flash_attention_2"
            except Exception:
                _univla_attn_impl = "sdpa"
            self.model = AutoModelForVision2Seq.from_pretrained(
                str(model_path),
                attn_implementation=_univla_attn_impl,
                torch_dtype=torch.bfloat16,
                low_cpu_mem_usage=True,
                trust_remote_code=True,
            ).to(self.device).eval()
            stats_path = model_path / "dataset_statistics.json"
            if stats_path.is_file():
                import json

                self.model.norm_stats = json.loads(stats_path.read_text(encoding="utf-8"))
            available_stats = set(getattr(self.model, "norm_stats", {}).keys())
            if self.unnorm_key not in available_stats and f"{self.unnorm_key}_no_noops" in available_stats:
                self.unnorm_key = f"{self.unnorm_key}_no_noops"
            self.processor = AutoProcessor.from_pretrained(str(model_path), trust_remote_code=True)
        except Exception as exc:
            raise ModelDependencyError("UniVLA", f"checkpoint loading failed: {exc}", code="checkpoint_error") from exc
        self._history: list[str] = [""]
        self.last_diagnostics: dict[str, Any] = {
            "uses_proprio": False,
            "replan_horizon": 1,
            "decoder_window": int(decoder_window),
            "norm_stats_ref": str(self.unnorm_key),
        }

    def get_probe_modules(self) -> dict[str, Any] | None:
        if getattr(self, "model", None) is None:
            return None
        mods: dict[str, Any] = {}
        if hasattr(self.model, "vision_backbone"):
            mods["C1"] = self.model.vision_backbone
        lm = getattr(self.model, "language_model", None)
        lm_inner = getattr(lm, "model", lm)
        if lm_inner is not None and hasattr(lm_inner, "norm"):
            mods["C2"] = lm_inner.norm
        if getattr(self, "decoder", None) is not None:
            mods["C3"] = self.decoder
        return mods or None

    def reset(self) -> None:
        self.decoder.reset()
        self._history = [""]

    def predict(self, observation: VLAObservation) -> np.ndarray:
        raw = observation.raw or {}
        if "agentview_image" in raw:
            # Use the published UniVLA LIBERO preprocessing exactly: rotate the
            # raw camera frame by 180 degrees, JPEG round-trip, then Lanczos
            # resize to 224 px.
            image = self._get_libero_image(raw, 224)
        else:
            image = observation.images.get("agentview_image")
            if image is None:
                image = observation.images.get("full_image")
            if image is None:
                image = next(iter(observation.images.values()))
            image = _as_uint8_rgb(image)[::-1, ::-1]
        from PIL import Image

        image = Image.fromarray(_as_uint8_rgb(image), mode="RGB")
        prompt = f"In: What action should the robot take to {str(observation.language).lower()}?\nOut:"
        if self._history[-1]:
            prompt = (
                f"In: What action should the robot take to {str(observation.language).lower()}? "
                f"History action {self._history[-1]}\nOut:"
            )
        try:
            inputs = self.processor(prompt, image).to(self.device, dtype=next(self.model.parameters()).dtype)
            latent, visual, generated_ids = self.model.predict_latent_action(
                **inputs, do_sample=True, temperature=0.75, top_p=0.9
            )
            stats = self.model.get_action_stats(self.unnorm_key)
            mask = stats.get("mask", np.ones_like(stats["q01"], dtype=bool))
            action = self.decoder(
                latent,
                visual,
                mask,
                np.asarray(stats["q01"]),
                np.asarray(stats["q99"]),
            )
            token_ids = np.asarray(generated_ids.detach().cpu(), dtype=np.int64).reshape(-1)
            offsets = token_ids - 32001
            if offsets.size != 4 or np.any(offsets < 0) or np.any(offsets >= 32):
                raise PolicyPredictionFailure(
                    f"unexpected UniVLA latent action token IDs: {token_ids.tolist()}"
                )
            self._history.append("".join(f"<ACT_{int(index)}>" for index in offsets))
        except PolicyPredictionFailure:
            raise
        except Exception as exc:
            raise RuntimeError(f"UniVLA latent-action inference failed: {exc}") from exc
        action = np.asarray(action, dtype=np.float32).reshape(-1)
        if action.size < 7:
            raise ValueError(f"UniVLA returned malformed action shape {action.shape}")
        # The published LIBERO evaluator maps [0, 1] gripper outputs and flips
        # its sign before sending the 7D action to robosuite.
        action[-1] = np.sign(2.0 * action[-1] - 1.0) * -1.0
        return np.clip(action[:7], -1.0, 1.0).astype(np.float32)

    def close(self) -> None:
        self.model = None
        self.processor = None
        self.decoder = None


class UniVLAPolicy(ExternalModelPolicy):
    model_id = "univla"
    model_type = "univla"
    family = "robot_foundation_model"
    default_frequency_hz = 10
    image_shape = "HWC RGB (UniVLA adapter preprocessing)"

    def __init__(self, **kwargs: Any):
        super().__init__(**kwargs)
        self.name = self.policy_name or "UniVLA"

    def _build_backend(self) -> VLAAdapter:
        if self.adapter_target:
            return self._build_external_backend()
        if self.checkpoint is None:
            raise ModelDependencyError(self.name, "checkpoint is required", code="missing_checkpoint")
        return _UniVLABackend(self.checkpoint, **self.adapter_kwargs)


__all__ = ["UniVLAPolicy"]
