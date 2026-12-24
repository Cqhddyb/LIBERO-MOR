"""Official TBD-VLA policy and serialized processors, with local backbone assets."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import numpy as np

from .common import action7


class TBDPolicy:
    def __init__(self, checkpoint_path, *, backbone_assets, device="cuda:0"):
        import torch
        import sys
        import types
        # The fork's top-level policies package eagerly imports unrelated
        # GR00T/EO-1 modules. Those optional modules require a newer Hub API
        # than this checkpoint's pinned stack. A minimal namespace package lets
        # Python load only the TBD-VLA modules and their shared base classes.
        if "lerobot.policies" not in sys.modules:
            package = types.ModuleType("lerobot.policies")
            import lerobot
            package.__path__ = [str(Path(location) / "policies") for location in lerobot.__path__]
            sys.modules["lerobot.policies"] = package
        from transformers import AutoConfig
        from transformers.models.qwen3_vl.modeling_qwen3_vl import Qwen3VLForConditionalGeneration
        from lerobot.configs import PreTrainedConfig
        from lerobot.policies.tbdvla.modeling_tbdvla import TBDVLAPolicy
        from lerobot.processor import PolicyProcessorPipeline
        from lerobot.processor.converters import policy_action_to_transition, transition_to_policy_action
        from lerobot.processor.env_processor import LiberoProcessorStep
        self.torch = torch
        path = Path(checkpoint_path)
        cfg = PreTrainedConfig.from_pretrained(str(path), local_files_only=True)
        cfg.device = device
        cfg.vlm_checkpoint = str(Path(backbone_assets))
        # Eager smoke avoids compilation warm-up while retaining the checkpoint's
        # SDPA backend, action horizon, diffusion steps and sampling parameters.
        cfg.compile_model = False
        cfg.gradient_checkpointing = False
        if cfg.output_features["action"].shape != (7,) and list(cfg.output_features["action"].shape) != [7]:
            raise ValueError("TBD checkpoint must produce seven LIBERO actions")
        backbone_config = AutoConfig.from_pretrained(backbone_assets, local_files_only=True)

        def from_architecture(*args, **kwargs):
            # The 4GB policy file already includes every Qwen weight. Instantiate
            # its architecture and then STRICTLY restore the full policy, avoiding
            # another download/load of the unfine-tuned backbone weights.
            # Create directly on the selected GPU. CPU bfloat16 initialization
            # of two billion parameters is unnecessarily slow; strict restoring
            # below still replaces all parameters before inference.
            with torch.device(device):
                return Qwen3VLForConditionalGeneration._from_config(
                    backbone_config, dtype=kwargs["torch_dtype"],
                    attn_implementation=kwargs["attn_implementation"])

        with patch.object(Qwen3VLForConditionalGeneration, "from_pretrained", side_effect=from_architecture):
            self.policy = TBDVLAPolicy.from_pretrained(path, config=cfg, strict=True, local_files_only=True)
        self.pre = PolicyProcessorPipeline.from_pretrained(
            path, config_filename="policy_preprocessor.json",
            overrides={"device_processor": {"device": device}})
        self.post = PolicyProcessorPipeline.from_pretrained(
            path, config_filename="policy_postprocessor.json",
            to_transition=policy_action_to_transition, to_output=transition_to_policy_action)
        self.env_processor = LiberoProcessorStep()
        self.metadata = {"model": "TBD-VLA", "checkpoint": str(path),
                         "backbone_assets": str(backbone_assets), "strict_loading": True,
                         "compile_model": False, "n_action_steps": cfg.n_action_steps,
                         "n_diffusion_steps": cfg.n_diffusion_steps,
                         "gripper": "native_libero_after_saved_unnormalizer"}

    def reset(self):
        self.policy.reset()
        self.pre.reset()
        self.post.reset()

    def _inputs(self, observation, language_instruction, robot_state):
        torch = self.torch
        def tensor(key):
            return torch.as_tensor(np.asarray(robot_state[key]), dtype=torch.float32)[None]
        batch = {
            "observation.robot_state": {"eef": {"pos": tensor("robot0_eef_pos"),
                                                  "quat": tensor("robot0_eef_quat")},
                                        "gripper": {"qpos": tensor("robot0_gripper_qpos")}},
        }
        for key, source in (("image", "agentview_image"), ("image2", "robot0_eye_in_hand_image")):
            image = np.array(observation[source], copy=True)
            batch[f"observation.images.{key}"] = torch.from_numpy(image).permute(2, 0, 1)[None].float() / 255
        batch = self.env_processor.observation(batch)
        # Saved preprocessor adds its own batch dimension for unbatched inputs.
        batch = {k: v[0] for k, v in batch.items()}
        batch["task"] = language_instruction
        return self.pre(batch)

    def predict(self, observation, language_instruction, robot_state):
        with self.torch.inference_mode():
            inputs = self._inputs(observation, language_instruction, robot_state)
            action = self.post(self.policy.select_action(inputs))
        return action7(action.detach().float().cpu().numpy()[0])

    def predict_chunk(self, observation, language_instruction, robot_state):
        """Decode once; run the saved postprocessor as for each select_action call."""
        with self.torch.inference_mode():
            inputs = self._inputs(observation, language_instruction, robot_state)
            chunk = self.policy.predict_action_chunk(inputs)
            if tuple(chunk.shape) != (1, self.policy.config.n_action_steps, 7):
                raise ValueError(f'Unexpected TBD-VLA policy output {chunk.shape}')
            return np.stack([self.post(a).detach().float().cpu().numpy()[0]
                             for a in chunk.transpose(0, 1)])
