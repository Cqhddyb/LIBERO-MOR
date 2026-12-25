"""Native TBD-VLA through the external Atlas Policy interface. No simulator imports."""
import hashlib
import os
from pathlib import Path
import random
import sys

import numpy as np

INTERFACE = dict(name='TBD-VLA-LIBERO-external',revision='399fc49ccc3450ea2056800e585b970856b3facb',
                 horizon=12,wrist=True,uses_language=True,uses_proprio=True)
BACKBONE = '89644892e4d85e24eaac8bacfd4f463576704203'
SEED = 60500
ROOT = Path(__file__).resolve().parents[3]
MULTI = ROOT/'experiments/shared/vla-diag-multimodel-and-pace'
PINS = {MULTI/'expansion_contract.py':'f8593cb2fa2a6d5b379759a3b808176e5a6d9542f1fbea19e536bd9e8543a64a',
        MULTI/'expansion_pins.json':'91a86249fbca6efa4e7ae07bd0d29b1a7d9809926cc974224ad0212c61234a99',
        ROOT/'benchmark_plugins/tbdvla.py':'e660c8f5dfdfff0f63fef526a7e76424c0cddcf59b734b51e95b6fb9ad872598',
        ROOT/'benchmark_plugins/common.py':'e11972b9fa3caae856cfe6f87a333a4cfd3bbefeea7abc5a4653460855e24909'}


def check_files():
    for f,digest in PINS.items():
        if hashlib.sha256(f.read_bytes().replace(b'\r\n',b'\n')).hexdigest()!=digest:
            raise ValueError('Native adapter dependency changed')


def check_config(cfg):
    if (cfg.chunk_size,cfg.n_action_steps,cfg.n_diffusion_steps,cfg.latency_timestep,cfg.max_task_tokens,
        cfg.precision,cfg.attn_implementation)!=(16,12,2,0,64,'bfloat16','sdpa'):
        raise ValueError('TBD contract mismatch')


class Policy:
    def __init__(self):
        check_files()
        sys.path[:0] = [str(MULTI),str(ROOT)]
        from expansion_contract import tbd_source, verify_snapshot, checked_chunk
        ckpt,base,repo = [os.environ[k] for k in ('ATLAS_TBD','ATLAS_QWEN','ATLAS_TBD_SOURCE')]
        if verify_snapshot(ckpt,'tbd')!=INTERFACE['revision'] or verify_snapshot(base,'qwen')!=BACKBONE:
            raise ValueError('TBD input revision drift')
        sys.path.insert(0,str(tbd_source(repo)))
        import torch, transformers, torchvision, tokenizers
        if (torch.__version__,torchvision.__version__,transformers.__version__,tokenizers.__version__)!=(
                '2.12.0+cu130','0.27.0+cu130','4.57.6','0.22.2') or torch.cuda.device_count()!=1:
            raise ValueError('Unexpected TBD runtime')
        from benchmark_plugins.tbdvla import TBDPolicy
        self.model = TBDPolicy(ckpt,backbone_assets=base)
        self.model.policy.eval()
        check_config(self.model.policy.config)
        self.tokenizer = self.model.policy.model.processor.tokenizer
        self.checked = checked_chunk

    def reset(self):
        random.seed(SEED)
        np.random.seed(SEED)
        self.model.torch.manual_seed(SEED)
        self.model.reset()

    def predict(self,obs):
        text = obs['instruction']
        if len(self.tokenizer.encode(text.lower().strip().replace('_',' '),add_special_tokens=False))>64:
            raise ValueError('TBD task token truncation')
        # The saved LiberoProcessorStep owns RGB orientation and proprioception conversion.
        views = {k:obs[k] for k in ('agentview_image','robot0_eye_in_hand_image')}
        state = {k:obs[k] for k in ('robot0_eef_pos','robot0_eef_quat','robot0_gripper_qpos')}
        return self.checked(self.model.predict_chunk(views,text,state),INTERFACE['horizon'])
