"""AT08n. Original TBD-VLA environment; use the same observation and action conversions as AT08l."""
import hashlib
import os
from pathlib import Path
import sys

import tbd_external as base

INTERFACE = base.INTERFACE.copy()
SEED = base.SEED
RUNTIME = dict(python='3.12', torch='2.7.1+cu126', torchvision='0.22.1+cu126',
               transformers='4.57.6', tokenizers='0.22.2')
BASE = 'c5fd15b77ef0df0c3f1da74ebea8734ea8b160d43daedbbeee0d370cb427412d'


def check_files():
    base.check_files()
    path = Path(__file__).resolve().with_name('tbd_external.py')
    if Path(base.__file__).resolve() != path or hashlib.sha256(path.read_bytes().replace(b'\r\n',b'\n')).hexdigest()!=BASE:
        raise ValueError('TBD base conversion drift')


def check_runtime(versions, devices):
    if versions != RUNTIME or devices != 1:
        raise ValueError('Expected the original TBD environment on exactly one device')


class Policy(base.Policy):
    def __init__(self):
        check_files()
        sys.path[:0] = [str(base.MULTI),str(base.ROOT)]
        from expansion_contract import tbd_source, verify_snapshot, checked_chunk
        ckpt, backbone, repo = [os.environ[k] for k in ('ATLAS_TBD','ATLAS_QWEN','ATLAS_TBD_SOURCE')]
        if verify_snapshot(ckpt,'tbd')!=INTERFACE['revision'] or verify_snapshot(backbone,'qwen')!=base.BACKBONE:
            raise ValueError('TBD input revision drift')
        sys.path.insert(0,str(tbd_source(repo)))
        import torch, transformers, torchvision, tokenizers
        check_runtime(dict(python='%s.%s'%sys.version_info[:2],torch=str(torch.__version__),
                           torchvision=torchvision.__version__,transformers=transformers.__version__,
                           tokenizers=tokenizers.__version__),torch.cuda.device_count())
        from benchmark_plugins.tbdvla import TBDPolicy
        self.model = TBDPolicy(ckpt,backbone_assets=backbone)
        self.model.policy.eval()
        base.check_config(self.model.policy.config)
        self.tokenizer = self.model.policy.model.processor.tokenizer
        self.checked = checked_chunk
