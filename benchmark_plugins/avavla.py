"""AVA-VLA official recurrent/active-attention inference, without checkpoint edits."""
from __future__ import annotations

from collections import deque
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from .common import action7, oxe_gripper, state8


class AVAPolicy:
    def __init__(self, checkpoint_path, *, suite, device="cuda:0"):
        import tensorflow as tf
        tf.config.set_visible_devices([], "GPU")
        import torch
        from transformers import AutoTokenizer
        from transformers.models.llama.modeling_llama import LlamaAttention
        import inspect
        if "extra_attn_weights" not in inspect.signature(LlamaAttention.forward).parameters:
            raise RuntimeError("AVA requires the pinned transformers-avavla fork")
        from experiments.robot import openvla_utils as upstream
        from prismatic.extern.hf.configuration_prismatic import OpenVLAConfig
        from prismatic.extern.hf.modeling_prismatic import OpenVLAForActionPrediction
        from prismatic.extern.hf.processing_prismatic import PrismaticImageProcessor, PrismaticProcessor

        self.upstream = upstream
        self.torch = torch
        upstream.DEVICE = torch.device(device)
        path = Path(checkpoint_path)
        self.cfg = SimpleNamespace(
            pretrained_checkpoint=str(path), model_family="openvla", use_l1_regression=True,
            use_diffusion=False, use_film=False, num_images_in_input=2, use_proprio=True,
            center_crop=True, num_open_loop_steps=8, load_in_8bit=False, load_in_4bit=False,
            num_diffusion_steps_train=50, num_diffusion_steps_inference=50,
            unnorm_key=f"{suite}_no_noops",
            multi_frame=SimpleNamespace(
                temporal_strategy="attn_weight", temporal_feature_source="action",
                temporal_feature_layer=-2, attn_weight_head_type="softmaxscore",
                attn_weight_score_config="(1.9, 0.1, 0.0)",
                attn_weight_sink_ids=[68, 75, 180, 187, 324, 331, 436, 443],
                attn_weight_sink_weight=1.0, attn_weight_attn_ratio=None))
        config = OpenVLAConfig.from_pretrained(path, local_files_only=True)
        if config.extra_attn_weights != {"force_eager_attn": True, "extra_layer_ids": list(range(32))}:
            raise ValueError("Unexpected AVA attention checkpoint configuration")
        # Calling upstream.get_vla would rewrite files inside the user's checkpoint.
        # Use the same model classes directly, with read-only local checkpoint loading.
        self.model, loading = OpenVLAForActionPrediction.from_pretrained(
            path, config=config, torch_dtype=torch.bfloat16, low_cpu_mem_usage=True,
            local_files_only=True, output_loading_info=True)
        if any(loading.get(k) for k in ("missing_keys", "unexpected_keys", "mismatched_keys", "error_msgs")):
            raise ValueError(f"AVA checkpoint loading mismatch: {loading}")
        self.model.vision_backbone.set_num_images_in_input(2)
        self.model = self.model.eval().to(device)
        self.model.norm_stats = json.loads((path / "dataset_statistics.json").read_text())
        if self.cfg.unnorm_key not in self.model.norm_stats:
            raise ValueError(f"Missing suite statistics: {self.cfg.unnorm_key}")
        # Load every processor setting from the local checkpoint using the
        # matching upstream classes; no auto-registration or checkpoint rewrite.
        self.processor = PrismaticProcessor(
            image_processor=PrismaticImageProcessor.from_pretrained(path, local_files_only=True),
            tokenizer=AutoTokenizer.from_pretrained(path, local_files_only=True))
        self.head = upstream.get_action_head(self.cfg, self.model.llm_dim)
        self.proprio = upstream.get_proprio_projector(self.cfg, self.model.llm_dim, 8)
        self.attention = upstream.get_vision_attn_weight_generator(
            self.cfg, self.model.llm_dim, int(np.sqrt(self.model.vision_backbone.get_num_patches())))
        self.metadata = {"model": "AVA-VLA", "suite": suite, "checkpoint": str(path),
                         "unnorm_key": self.cfg.unnorm_key, "history": "action_hidden_states",
                         "action_chunk": 8, "gripper": "oxe_to_libero", "loading": loading}
        self.reset()

    def reset(self):
        self.actions = deque()
        self.temporal_context = None

    def predict(self, observation, language_instruction, robot_state):
        if not self.actions:
            obs = {
                "full_image": self.upstream.resize_image_for_policy(
                    np.asarray(observation["agentview_image"])[::-1, ::-1], 224),
                "wrist_image": self.upstream.resize_image_for_policy(
                    np.asarray(observation["robot0_eye_in_hand_image"])[::-1, ::-1], 224),
                "state": state8(robot_state),
            }
            with self.torch.inference_mode():
                actions, _, _, hidden, _ = self.upstream.get_vla_action(
                    self.cfg, self.model, self.processor, obs, language_instruction,
                    action_head=self.head, proprio_projector=self.proprio,
                    temporal_context=self.temporal_context,
                    vision_attn_weight_generator=self.attention)
            if hidden is None or len(actions) != 8:
                raise ValueError("AVA did not produce the expected recurrent 8-action chunk")
            self.temporal_context = hidden.detach()
            self.actions.extend(oxe_gripper(a) for a in actions)
        return action7(self.actions.popleft())
