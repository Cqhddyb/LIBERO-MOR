"""AT08r native 5.4 policy; do not put a legacy transformers overlay on PYTHONPATH."""
import inspect
import os
import sys

from tbd_original import BASE, check_files, base

INTERFACE = base.INTERFACE.copy()
SEED = base.SEED
RUNTIME = dict(python='3.12', torch='2.7.1+cu126', torchvision='0.22.1+cu126',
               transformers='5.4.0', tokenizers='0.22.2', huggingface_hub='1.33.0')


def check_runtime(versions, devices):
    if versions != RUNTIME or devices != 1:
        raise ValueError('Expected the native 5.4 TBD environment on exactly one device')


class Policy(base.Policy):
    def __init__(self):
        check_files()
        sys.path[:0] = [str(base.MULTI),str(base.ROOT)]
        from expansion_contract import tbd_source, verify_snapshot, checked_chunk
        ckpt, backbone, repo = [os.environ[k] for k in ('ATLAS_TBD','ATLAS_QWEN','ATLAS_TBD_SOURCE')]
        if verify_snapshot(ckpt,'tbd')!=INTERFACE['revision'] or verify_snapshot(backbone,'qwen')!=base.BACKBONE:
            raise ValueError('TBD input revision drift')
        sys.path.insert(0,str(tbd_source(repo)))
        import torch, transformers, torchvision, tokenizers, huggingface_hub
        check_runtime(dict(python='%s.%s'%sys.version_info[:2],torch=str(torch.__version__),
                           torchvision=torchvision.__version__,transformers=transformers.__version__,
                           tokenizers=tokenizers.__version__,huggingface_hub=huggingface_hub.__version__),
                      torch.cuda.device_count())
        from transformers.models.qwen3_vl.modeling_qwen3_vl import Qwen3VLModel
        if 'mm_token_type_ids' not in inspect.signature(Qwen3VLModel.get_rope_index).parameters:
            raise ValueError('Unexpected Qwen vision position API')
        from benchmark_plugins.tbdvla import TBDPolicy
        self.model = TBDPolicy(ckpt,backbone_assets=backbone)
        self.model.policy.eval()
        base.check_config(self.model.policy.config)
        self.tokenizer = self.model.policy.model.processor.tokenizer
        self.checked = checked_chunk
