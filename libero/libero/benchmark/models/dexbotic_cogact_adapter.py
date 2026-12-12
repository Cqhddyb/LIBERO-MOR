"""Dexbotic CogACT LIBERO checkpoint, using its upstream inference implementation."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any
from unittest.mock import patch

import numpy as np

from ..vla_adapters import VLAAdapter, VLAObservation, _image_from_observation
from .cogact_adapter import _cogact_action_to_libero


def _dexbotic_action_to_libero(action: np.ndarray, *, gripper_mode: str,
                              clip_continuous: bool = True) -> np.ndarray:
    """Make the checkpoint's gripper contract explicit for the protocol audit.

    ``native`` preserves LIBERO controller actions; ``native_binary`` only
    thresholds their sign. ``legacy_oxe`` reproduces the old adapter, whose
    [0, 1] gripper assumption belongs to the OXE Base checkpoint.
    """
    if gripper_mode == "legacy_oxe":
        return _cogact_action_to_libero(action, clip_continuous=clip_continuous)
    value = np.asarray(action, dtype=np.float32).copy()
    if value.shape != (7,) or not np.isfinite(value).all():
        raise ValueError(f"invalid Dexbotic action: {value.shape}")
    if clip_continuous:
        value[:6] = np.clip(value[:6], -1.0, 1.0)
    if gripper_mode == "native_binary":
        value[-1] = 1.0 if value[-1] >= 0 else -1.0
    elif gripper_mode != "native":
        raise ValueError(f"unknown gripper mode: {gripper_mode}")
    return value


class DexboticCogACTBackend(VLAAdapter):
    def __init__(self, checkpoint: str, *, device: str = "cuda:0",
                 repo_path: str | None = None, replan_steps: int = 16,
                 cfg_scale: float = 1.5, num_ddim_steps: int = 10,
                 clip_continuous_actions: bool = True,
                 gripper_mode: str = "native", **_: Any):
        if gripper_mode not in {"native", "native_binary", "legacy_oxe"}:
            raise ValueError(f"unknown gripper mode: {gripper_mode}")
        self.gripper_mode = gripper_mode
        root = Path(__file__).resolve().parents[4]
        upstream = Path(repo_path) if repo_path else root / "third_party/dexbotic"
        sys.path.insert(0, str(upstream))
        import torch
        from transformers import (AutoTokenizer, CLIPImageProcessor, CLIPVisionConfig,
                                  CLIPVisionModel, Qwen2Config)
        from dexbotic.model.cogact.cogact_arch import CogActConfig, CogACTForCausalLM
        from dexbotic.model.modules.mm_vision.clip.clip_encoder import CLIPVisionTower

        path = Path(checkpoint)
        raw = json.loads((path / "config.json").read_text())
        if raw.get("model_type") != "dexbotic_cogact" or raw.get("action_dim") != 7:
            raise ValueError("expected a dexbotic_cogact checkpoint with 7-D actions")
        if raw.get("mm_vision_tower") != "openai/clip-vit-large-patch14-336":
            raise ValueError("unrecognized vision tower; offline constructor requires CLIP ViT-L/14-336")
        config = CogActConfig.from_dict(raw)
        # Both backbones' trained weights are already in these safetensors.
        # Construct exactly their architecture without fetching duplicate weights.
        llm = {k: v for k, v in raw.items() if k in Qwen2Config().to_dict()}
        llm.pop("model_type", None)
        config.llm_config = Qwen2Config(**llm)
        config.llm_config._attn_implementation = "sdpa"
        config.init_llm_weights = False

        def initialize_clip(tower):
            clip = CLIPVisionConfig(hidden_size=1024, intermediate_size=4096,
                                    num_hidden_layers=24, num_attention_heads=16,
                                    image_size=336, patch_size=14, projection_dim=768,
                                    hidden_act="quick_gelu", layer_norm_eps=1e-5)
            tower.vision_tower = CLIPVisionModel(clip)
            tower.image_processor = CLIPImageProcessor(
                size={"shortest_edge": 336}, crop_size={"height": 336, "width": 336})
            tower.vision_tower.requires_grad_(False)
            tower.is_loaded = True

        with patch.object(CLIPVisionTower, "load_model", initialize_clip):
            self.model, loading = CogACTForCausalLM.from_pretrained(
                str(path), config=config, torch_dtype=torch.bfloat16,
                low_cpu_mem_usage=True, device_map={"": str(device)},
                local_files_only=True, output_loading_info=True)
        for key in ("missing_keys", "unexpected_keys", "mismatched_keys", "error_msgs"):
            if loading.get(key):
                raise ValueError(f"incomplete Dexbotic checkpoint load: {key}={loading[key]}")
        self.model.eval()
        # The checkpoint's tokenizer.json was produced by a newer tokenizers
        # schema than the pinned runtime can parse.  CogACT only needs the
        # deterministic Qwen2 BPE vocabulary here; the slow tokenizer uses the
        # same local vocab/merges files and avoids a fast-tokenizer schema
        # mismatch without changing token ids.
        self.tokenizer = AutoTokenizer.from_pretrained(
            str(path), local_files_only=True, use_fast=False,
        )
        self.norm_stats = json.loads((path / "norm_stats.json").read_text())["default"]
        if len(self.norm_stats["min"]) != 7 or len(self.norm_stats["max"]) != 7:
            raise ValueError("Dexbotic LIBERO normalization must have 7 dimensions")
        if self.gripper_mode.startswith("native") and not (
            self.norm_stats["min"][-1] < 0 < self.norm_stats["max"][-1]
        ):
            raise ValueError("native LIBERO gripper requires signed checkpoint statistics")
        self.replan_steps = int(replan_steps)
        if not 1 <= self.replan_steps <= int(config.chunk_size):
            raise ValueError("replan_steps must be within the checkpoint action chunk")
        self.cfg_scale = float(cfg_scale)
        self.num_ddim_steps = int(num_ddim_steps)
        self.clip_continuous_actions = bool(clip_continuous_actions)
        self._actions: list[np.ndarray] = []
        self.last_diagnostics: dict[str, Any] = {}
        print("DEXBOTIC_COGACT_LOAD_PASS: all checkpoint tensors matched", flush=True)

    def get_probe_modules(self) -> dict[str, Any] | None:
        if getattr(self, "model", None) is None:
            return None
        mods: dict[str, Any] = {}
        getter = getattr(self.model, "get_vision_tower", None)
        vt = getter() if callable(getter) else getattr(getattr(self.model, "model", None), "vision_tower", None)
        if vt is not None:
            mods["C1"] = getattr(vt, "vision_tower", vt)
        inner = getattr(self.model, "model", self.model)
        if hasattr(inner, "norm"):
            mods["C2"] = inner.norm
        for attr in ("action_model", "action_head", "diffusion_head"):
            if hasattr(self.model, attr):
                mods["C3"] = getattr(self.model, attr)
                break
        return mods or None

    def reset(self) -> None:
        self._actions.clear()
        self.last_diagnostics = {
            "uses_proprio": False,
            "replan_horizon": self.replan_steps,
            "norm_stats_ref": "norm_stats.json:default",
        }

    def predict(self, observation: VLAObservation) -> np.ndarray:
        if not self._actions:
            import torch
            from PIL import Image
            from dexbotic.constants import DEFAULT_IMAGE_TOKEN, IMAGE_TOKEN_INDEX
            from dexbotic.tokenization.conversation import conv_templates
            from dexbotic.tokenization.tokenization import tokenizer_image_token

            image = Image.fromarray(_image_from_observation(observation))
            conv = conv_templates[self.model.config.chat_template].copy()
            conv.append_message(conv.roles[0], DEFAULT_IMAGE_TOKEN + "\n" + str(observation.language))
            conv.append_message(conv.roles[1], " ")
            prompt = conv.get_prompt()
            tokens = tokenizer_image_token(prompt, self.tokenizer, IMAGE_TOKEN_INDEX,
                                           return_tensors="pt").unsqueeze(0).to(self.model.device)
            images = self.model.process_images([image]).to(device=self.model.device, dtype=self.model.dtype)
            with torch.inference_mode():
                actions = np.asarray(self.model.inference_action(tokens, images, {
                    "cfg_scale": self.cfg_scale, "num_ddim_steps": self.num_ddim_steps,
                    "action_norms": self.norm_stats,
                }), dtype=np.float32)
            if actions.shape != (int(self.model.config.chunk_size), 7) or not np.isfinite(actions).all():
                raise ValueError(f"invalid Dexbotic action chunk: {actions.shape}")
            # Select the checkpoint action convention explicitly. The generic
            # upstream RLDS wrapper is not evidence that a native LIBERO
            # checkpoint needs OXE's gripper sign inversion.
            converted = [
                _dexbotic_action_to_libero(
                    a, gripper_mode=self.gripper_mode,
                    clip_continuous=self.clip_continuous_actions,
                ) for a in actions[:self.replan_steps]
            ]
            self._actions.extend(converted)
            raw = np.asarray(actions, dtype=np.float32)
            denorm_min = raw.min(axis=0).tolist()
            denorm_max = raw.max(axis=0).tolist()
            continuous = raw[:, :6]
            clipped_count = int(np.count_nonzero((continuous < -1.0) | (continuous > 1.0)))
            self.last_diagnostics = {"prompt": prompt, "action_chunk_shape": list(actions.shape),
                                     "unnormalized_first_action": actions[0].tolist(),
                                     "action_min": denorm_min, "action_max": denorm_max,
                                     "continuous_clip_count": clipped_count,
                                     "clip_continuous_actions": self.clip_continuous_actions,
                                     "gripper_mode": self.gripper_mode,
                                     "replan_steps": self.replan_steps,
                                     "image_shape": list(np.asarray(image).shape),
                                     "image_dtype": str(np.asarray(image).dtype),
                                     "image_range": [int(np.asarray(image).min()), int(np.asarray(image).max())]}
        return self._actions.pop(0)

    def close(self) -> None:
        self._actions.clear()
        self.model = None
