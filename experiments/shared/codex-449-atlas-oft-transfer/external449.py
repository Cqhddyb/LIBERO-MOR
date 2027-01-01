"""OFT policy for the standalone VLA worker. A trusted, pre-admitted, offline runtime is required."""
import hashlib
import importlib.util
import os
from pathlib import Path
import random
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
HELPERS = {'code449.py':'9979ac79c9b270352c8027c4c3162fd5e50e30ffe4d18d90481aba4476bd13d9',
           'oft449.py':'5d93bf9f31ffddba1d7955c3b8b2f2b6dd697ddaa0c5739fe63247948f2cdb45',
           'snapshot449.py':'16002b4b52e7c11b5f0150539d2506b7fa5ee7acb02ef387f6a75ea974f04cf2'}
for name, expected in HELPERS.items():
    if hashlib.sha256((HERE/name).read_bytes().replace(b'\r\n',b'\n')).hexdigest()!=expected:
        raise ValueError('OFT helper changed')
sys.path.insert(0,str(HERE))
import code449 as code
import snapshot449 as weights
import oft449 as core
from snapshot449 import need

INTERFACE = dict(name='OpenVLA-OFT-joint-fixed-object',wrist=True,uses_language=True,uses_proprio=True,horizon=8,
                 revision=code.pin([weights.LOCK,code.CODE,core.ADAPTER,core.STATS,core.RESET_SEED,HELPERS]))


def local(name):
    path = Path(os.environ[name])
    need(path.is_dir() and path.is_absolute() and path.resolve(strict=True)==path, 'bad asset directory')
    return path


def before_load():
    need(sys.flags.isolated and sys.flags.dont_write_bytecode and
         all(os.getenv(k)=='1' for k in ('HF_HUB_OFFLINE','TRANSFORMERS_OFFLINE')),
         'use an isolated bytecode-free offline worker')
    need(not {'prismatic','experiments','transformers','libero','mujoco','robosuite'} & set(sys.modules),
         'nonempty import state')
    snapshot = local('OFT449_SNAPSHOT')
    repo = local('OFT449_SOURCE')
    transformer = local('OFT449_TRANSFORMERS')
    cache = local('HF_MODULES_CACHE')
    need(transformer.name=='transformers' and not any(cache.iterdir()), 'not a fresh modules cache')
    roots = (snapshot,repo,transformer,cache)
    need(len(set(roots))==len(roots) and not any(a in b.parents for a in roots for b in roots), 'overlapping roots')
    manifest = code.pinned()
    code.checkout(repo,manifest[code.OFT])
    code.checkout(transformer,manifest[code.TRANSFORMERS])
    weights.verify(snapshot)
    code.audit(snapshot,repo)
    return roots


def configure(api,snapshot,repo):
    adapter = api.OpenVLAOFTAdapter(str(snapshot),repo_path=str(repo),suite=None,unnorm_key=core.STATS,
          device='cuda:0',center_crop=True,num_images_in_input=2,use_proprio=True,num_open_loop_steps=8,
          use_l1_regression=True,use_diffusion=False,use_film=False,load_in_4bit=False,load_in_8bit=False)
    core.check(adapter)
    need(adapter.model.vision_backbone.get_num_images_in_input()==2,'failed to activate both cameras')
    return adapter


def load():
    snapshot,repo,transformer,cache = before_load()
    sys.path[:0] = [str(repo),str(transformer.parent)]
    # The two upstream robot helpers are in a namespace package; a competing regular package wins over it.
    for name,root in [('experiments',repo/'experiments'),('prismatic',repo/'prismatic'),('transformers',transformer)]:
        spec = importlib.util.find_spec(name)
        need(spec is not None and list(spec.submodule_search_locations or [])==[str(root)], 'shadowed '+name)
    import torch
    need(torch.cuda.device_count()==1,'requires the one pre-admitted device')
    api = core.helper()
    adapter = configure(api,snapshot,repo)
    params = (adapter.model,adapter.proprio_projector,adapter.action_head)
    need(adapter.model.dtype==torch.bfloat16 and all(p.device==torch.device('cuda:0') for net in params
         for p in net.parameters()) and not any(net.training for net in params), 'model device or mode')
    constants = sys.modules['prismatic.vla.constants']
    need((constants.ROBOT_PLATFORM,constants.NUM_ACTIONS_CHUNK,constants.ACTION_DIM,constants.PROPRIO_DIM,
          constants.ACTION_PROPRIO_NORMALIZATION_TYPE.value)==('LIBERO',8,7,8,'bounds_q99'), 'platform drift')
    for module in ('experiments.robot.robot_utils','experiments.robot.openvla_utils'):
        need(Path(sys.modules[module].__file__).resolve()==repo/(module.replace('.','/')+'.py'), 'foreign robot code')
    # The native helper uses dynamic Auto classes. Accept only code loaded from the fresh, dedicated cache.
    for obj,name in [(adapter.model,'modeling_prismatic.py'),(adapter.processor,'processing_prismatic.py'),
                     (adapter.model.config,'configuration_prismatic.py')]:
        p = Path(sys.modules[type(obj).__module__].__file__).resolve()
        need(cache in p.parents and p.name==name and p.read_bytes()==(snapshot/name).read_bytes(), 'auto code drift')
    weights.verify(snapshot)
    return api,adapter,torch


class Policy:
    def __init__(self):
        self.api,self.backend,self.torch = load()
        self.ready = False

    def reset(self):
        self.ready = False
        random.seed(core.RESET_SEED)
        np.random.seed(core.RESET_SEED)
        self.torch.manual_seed(core.RESET_SEED)
        self.backend.reset()
        core.check(self.backend)
        need(not self.backend._actions,'uncleared policy queue')
        self.ready = True

    def predict(self, obs):
        need(self.ready,'reset required')
        self.ready = False
        with self.torch.inference_mode():
            chunk = core.predict(self.api,self.backend,obs)
        need(not self.backend._actions,'two competing queues')
        self.ready = True
        return chunk
