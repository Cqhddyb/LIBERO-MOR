"""External Policy example for lerobot/smolvla_libero; no evaluator imports."""
import hashlib
import os
from pathlib import Path
import random

import numpy as np

INTERFACE = {
    'name': 'SmolVLA-LIBERO-external',
    'revision': '9a9f6413e42c0f332fccbce9a0dc796af2790f82cf002f791cdbf7e01e1afca8',
    'horizon': 10,
    'wrist': True,
    'uses_proprio': True,
    'uses_language': True,
}
RESET_SEED = 60500


def state8(obs):
    q = np.asarray(obs['robot0_eef_quat'], dtype=np.float64)
    w = np.clip(q[3], -1., 1.)
    denom = np.sqrt(1. - w * w)
    axis = np.zeros(3) if denom < 1e-8 else q[:3] * 2 * np.arccos(w) / denom
    return np.concatenate((obs['robot0_eef_pos'], axis, obs['robot0_gripper_qpos'])).astype(np.float32)


def image(obs, key):
    # Raw LIBERO observations: rotate both views once before HWC -> CHW.
    return np.ascontiguousarray(obs[key][::-1, ::-1].transpose(2, 0, 1))


class Policy:
    def __init__(self):
        import torch
        from lerobot.configs.policies import PreTrainedConfig
        from lerobot.policies.factory import make_pre_post_processors
        from lerobot.policies.smolvla.modeling_smolvla import SmolVLAPolicy

        root = Path(os.environ['SMOLVLA_LIBERO']).resolve(strict=True)
        h = hashlib.sha256()
        with (root / 'model.safetensors').open('rb') as f:
            for block in iter(lambda: f.read(8 << 20), b''):
                h.update(block)
        if h.hexdigest() != INTERFACE['revision']:
            raise ValueError('Unexpected SmolVLA weights')
        cfg = PreTrainedConfig.from_pretrained(str(root))
        cfg.load_vlm_weights = False
        if cfg.n_action_steps != INTERFACE['horizon'] or torch.cuda.device_count() != 1:
            raise ValueError('Expected H=10 and one visible CUDA device')
        self.model = SmolVLAPolicy.from_pretrained(str(root), config=cfg).to('cuda:0').eval()
        self.pre, self.post = make_pre_post_processors(policy_cfg=self.model.config, pretrained_path=str(root))

    def reset(self):
        import torch
        random.seed(RESET_SEED)
        np.random.seed(RESET_SEED)
        torch.manual_seed(RESET_SEED)
        torch.cuda.manual_seed_all(RESET_SEED)
        self.model.reset()

    def predict(self, obs):
        import torch
        batch = self.pre({
            'observation.images.image': torch.from_numpy(image(obs, 'agentview_image')).float().div_(255),
            'observation.images.image2': torch.from_numpy(image(obs, 'robot0_eye_in_hand_image')).float().div_(255),
            'observation.state': torch.from_numpy(state8(obs)),
            'task': obs['instruction'],
        })
        with torch.inference_mode():
            actions = self.model.predict_action_chunk(batch)
            result = []
            for i in range(INTERFACE['horizon']):
                step = self.post(actions[:, i, :])
                if isinstance(step, dict):
                    step = step['action']
                result.append(step.detach().float().cpu().numpy().reshape(7))
        raw = np.stack(result)
        if not np.isfinite(raw).all():
            raise ValueError('Nonfinite policy prediction before clipping')
        return np.clip(raw, -1., 1.)
