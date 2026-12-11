"""Octo checkpoints with explicit target-embodiment statistics and input contract."""
from __future__ import annotations

from collections import deque
import hashlib
import json
from pathlib import Path

import numpy as np

from .common import action7, oxe_gripper


class OctoPolicy:
    def __init__(self, checkpoint_path, *, statistics_path, statistics_key, step=None,
                 action_horizon=4, expected_platform="gpu", action_space="libero"):
        import jax
        devices = jax.devices()  # Initialize JAX before TensorFlow's CUDA runtime.
        if not any(d.platform == expected_platform for d in devices):
            raise RuntimeError(f"Octo expected {expected_platform}, found {devices}")
        import tensorflow as tf
        tf.config.set_visible_devices([], "GPU")
        from octo.model.octo_model import OctoModel
        self.jax, self.tf = jax, tf
        path = Path(checkpoint_path)
        self.model = OctoModel.load_pretrained(str(path), step=step)
        example = self.model.example_batch["observation"]
        self.window = int(example["timestep_pad_mask"].shape[1])
        self.image_shapes = {k: tuple(v.shape[-3:-1]) for k, v in example.items()
                             if k.startswith("image_")}
        if "image_primary" not in self.image_shapes or not set(self.image_shapes) <= {"image_primary", "image_wrist"}:
            raise ValueError(f"Unsupported Octo observation contract: {self.image_shapes}")
        stats_path = Path(statistics_path)
        stats = json.loads(stats_path.read_text())[statistics_key]["action"]
        if len(stats["mean"]) != 7 or stats["mask"] != [True] * 6 + [False]:
            raise ValueError("Expected 7D LIBERO action statistics with unnormalized gripper")
        self.stats = {k: np.asarray(v) for k, v in stats.items()}
        self.action_horizon = int(action_horizon)
        if action_space not in {"libero", "oxe_metres_euler"}:
            raise ValueError(f"Unknown action space: {action_space}")
        self.action_space = action_space
        self.metadata = {"checkpoint": str(path), "checkpoint_step": step,
                         "statistics_path": str(stats_path), "statistics_key": statistics_key,
                         "statistics_sha256": hashlib.sha256(stats_path.read_bytes()).hexdigest(),
                         "normalization": "normal", "window": self.window,
                         "images": self.image_shapes, "gripper": "oxe_to_libero",
                         "action_horizon": self.action_horizon,
                         "action_space": self.action_space,
                         "normalization_transfer": stats_path.parent.resolve() != path.resolve()}
        self.set_seed(0)
        self.reset()

    def set_seed(self, seed):
        self.rng = self.jax.random.PRNGKey(seed)

    def reset(self):
        self.history = deque(maxlen=self.window)
        self.actions = deque()
        self.task_language, self.task = None, None
        self.timestep = 0

    def _resize(self, image, size):
        tf = self.tf
        # Same deterministic resize/average-crop contract as upstream
        # ResizeImageWrapper; rotating raw LIBERO images matches RLDS orientation.
        value = tf.image.resize(image[::-1, ::-1], size, method="lanczos3", antialias=True)
        side = np.sqrt(0.9)
        offset = (1 - side) / 2
        box = np.asarray([[offset, offset, offset + side, offset + side]], dtype=np.float32)
        value = tf.image.crop_and_resize(value[None], box, [0], size)[0]
        return tf.cast(tf.clip_by_value(tf.round(value), 0, 255), tf.uint8).numpy()

    def _observation(self):
        frames = [self.history[0]] * (self.window - len(self.history)) + list(self.history)
        mask = np.asarray([[False] * (self.window - len(self.history)) +
                           [True] * len(self.history)], dtype=bool)
        source = {"image_primary": "agentview_image", "image_wrist": "robot0_eye_in_hand_image"}
        obs = {k: np.stack([self._resize(frame[source[k]], shape) for frame in frames])[None]
               for k, shape in self.image_shapes.items()}
        obs["timestep_pad_mask"] = mask
        obs["timestep"] = np.asarray([list(range(max(0, self.timestep - self.window), self.timestep))])
        if obs["timestep"].shape[1] < self.window:
            obs["timestep"] = np.pad(obs["timestep"], ((0, 0), (self.window - obs["timestep"].shape[1], 0)))
        obs["pad_mask_dict"] = {k: mask.copy() for k in (*self.image_shapes, "timestep")}
        return obs

    def predict(self, observation, language_instruction, robot_state):
        del robot_state  # These two checkpoints do not have a proprio tokenizer.
        self.history.append({k: np.asarray(observation[k]).copy() for k in
                             ("agentview_image", "robot0_eye_in_hand_image")})
        self.timestep += 1
        if not self.actions:
            if language_instruction != self.task_language:
                self.task_language = language_instruction
                self.task = self.model.create_tasks(texts=[language_instruction])
            self.rng, sample_rng = self.jax.random.split(self.rng)
            obs = self._observation()
            chunk = self.model.sample_actions(
                obs, self.task, timestep_pad_mask=obs["timestep_pad_mask"], rng=sample_rng,
                unnormalization_statistics=self.stats)
            chunk = np.asarray(self.jax.device_get(chunk), dtype=np.float32)
            if chunk.ndim != 3 or chunk.shape[0] != 1 or chunk.shape[2] != 7 or chunk.shape[1] < self.action_horizon:
                raise ValueError(f"Unexpected Octo action chunk: {chunk.shape}")
            for action in chunk[0, :self.action_horizon]:
                if self.action_space == "oxe_metres_euler":
                    from scipy.spatial.transform import Rotation
                    action = action.copy()
                    action[:3] /= 0.05
                    action[3:6] = Rotation.from_euler("xyz", action[3:6]).as_rotvec() / 0.5
                    action[:6] = np.clip(action[:6], -1, 1)
                self.actions.append(oxe_gripper(action))
        return action7(self.actions.popleft())
