"""Import/transform preflight, only on a trusted offline installation. No checkpoint load."""
import datetime
from importlib.metadata import version
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_pi05_chunk as p


def inspect():
    p.need(os.environ.get('CUDA_VISIBLE_DEVICES') == '' and os.environ.get('JAX_PLATFORMS') == 'cpu',
           'hide accelerators before starting the interpreter')
    source, root, tok = [Path(os.environ['VLA_PI05_' + k]) for k in ('SOURCE','CHECKPOINT','TOKENIZER')]
    code = p.assets(source,root,tok)
    sys.path[:0] = [str(source/'src'),str(source/'packages/openpi-client/src')]
    with patch.object(datetime,'UTC',datetime.timezone.utc,create=True):
        from openpi.shared import download
        from openpi.training import config
        from openpi.policies import policy_config
        from openpi_client import image_tools
        from openpi.models.tokenizer import PaligemmaTokenizer
    p.sources(source,code)
    cfg = config.get_config('pi05_libero')
    p.need(callable(policy_config.create_trained_policy) and cfg.name == 'pi05_libero' and cfg.model.pi05 is True
           and cfg.model.discrete_state_input is False and cfg.model.action_horizon == 10 and
           cfg.data.extra_delta_transform is False, 'configuration changed')
    with p.local_only(download,cfg,root,tok):
        cfg_data = cfg.data.create(cfg.assets_dirs,cfg.model)
        p.need(cfg_data.asset_id == 'physical-intelligence/libero' and cfg_data.norm_stats is not None,
               'missing own normalization')
        words = PaligemmaTokenizer(max_len=cfg.model.max_token_len)
        rgb = np.arange(256*256*3,dtype=np.uint8).reshape(256,256,3)
        packet = p.observation({p.FRONT:rgb,p.WRIST:rgb.transpose(1,0,2),'instruction':'Move the toy to the tray.'},
                               image_tools)
        ids,mask = words.tokenize(packet['prompt'])
    p.sources(source,code)
    p.need(not {'mujoco','robosuite','libero'}.intersection(sys.modules),'unexpected simulator import')
    dist = ('jax','jaxlib','jax-cuda12-plugin','flax','orbax-checkpoint','numpy','pillow','sentencepiece',
            'transformers','torch','optax','tyro','einops','etils','typing-extensions','datasets')
    return dict(kind='import-and-preprocessing-only',source=p.SOURCE,checkpoint=p.INTERFACE['revision'],
                adapter=p.sha(Path(p.__file__)),tokenizer=p.TOKENIZER,packages={k:version(k) for k in dist},
                text=p.digest([ids.tolist(),mask.tolist()]),rgb=[p.hashlib.sha256(packet['observation/'+k].tobytes()).hexdigest()
                    for k in ('image','wrist_image')],models_loaded=0,score=None)


if __name__ == '__main__':
    print(json.dumps(inspect(),sort_keys=True))
