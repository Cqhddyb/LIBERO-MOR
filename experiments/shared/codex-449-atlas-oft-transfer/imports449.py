"""CPU import and image-path probe for a pre-verified private OFT stage. Never loads weights."""
import contextlib
import hashlib
import importlib.machinery
import importlib.metadata as metadata
import importlib.util
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch


KIT = Path('experiments/shared/codex-449-atlas-oft-transfer')
OFFLINE = dict(CUDA_VISIBLE_DEVICES='',NVIDIA_VISIBLE_DEVICES='void',USE_TF='0',USE_TORCH='1',
               HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',
               HF_HUB_DISABLE_IMPLICIT_TOKEN='1',TOKENIZERS_PARALLELISM='false',ACCELERATE_USE_CPU='true',
               OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1')


def need(test, why):
    if not test:
        raise ValueError(why)


def environment(home):
    return dict(OFFLINE,PATH='/usr/bin:/bin',LANG='C.UTF-8',HOME=str(home),TMPDIR=str(home),
                HF_HOME=str(home/'hf'),HF_MODULES_CACHE=str(home/'modules'),XDG_CACHE_HOME=str(home/'cache'))


def restricted(event,args,root):
    # Extra diagnostics for trusted pinned packages. Not a sandbox for arbitrary participant code.
    if event in ('socket.connect','socket.getaddrinfo','socket.sendto','socket.gethostbyname',
                 'os.system','os.exec','os.posix_spawn'):
        raise PermissionError('offline imports only: '+event)
    if event=='subprocess.Popen':
        need(args[0] in ('/sbin/ldconfig','/usr/sbin/ldconfig','ldconfig') and list(args[1])[1:]==['-p'],
             'unapproved subprocess: '+str(args[0]))
    if event in ('open','os.listdir','os.scandir') and args and isinstance(args[0],(str,bytes)):
        p = Path(os.path.abspath(os.fsdecode(args[0])))
        if p==root/'snapshot' or root/'snapshot' in p.parents or p.name.endswith(('.safetensors','.pt','.pth')):
            raise PermissionError('weight or site-hook access')
        if '.ssh' in p.parts or str(p).startswith('/dev/nvidia'):
            raise PermissionError('unexpected host or hardware input')


def exact(paths,root):
    items = list(paths or [])
    need(len(items)==1 and os.fspath(items[0])==str(root),'non-unique or unexpected package path')
    return type(items[0]).__name__


def routes(repo,fork):
    kinds = {}
    for name,root in [('experiments',repo/'experiments'),('prismatic',repo/'prismatic'),('transformers',fork)]:
        spec = importlib.util.find_spec(name)
        need(spec is not None,'missing '+name)
        kinds[name] = exact(spec.submodule_search_locations,root)
        fresh = importlib.machinery.PathFinder.find_spec(name,sys.path)
        need(fresh is not None,'unresolvable '+name)
        exact(fresh.submodule_search_locations,root)
        if name in sys.modules:
            mod = sys.modules[name]
            exact(mod.__path__,root)
            if name!='experiments':
                need(os.fspath(mod.__file__)==str(root/'__init__.py'),'wrong root module: '+name)
    return kinds


def check_origin(modules,repo,fork,layer):
    required = {'transformers':fork,'prismatic':repo/'prismatic',
                'experiments.robot.robot_utils':repo/'experiments/robot',
                'experiments.robot.openvla_utils':repo/'experiments/robot',
                'prismatic.models.action_heads':repo/'prismatic/models',
                'prismatic.models.projectors':repo/'prismatic/models',
                'prismatic.vla.constants':repo/'prismatic/vla'}
    for name in ('torch','torchvision','timm','numpy','tokenizers','diffusers','PIL','huggingface_hub'):
        required[name] = layer/name
    for name,parent in required.items():
        path = Path(modules[name].__file__)
        need(path.resolve(strict=True)==path and path.parent==parent,'unexpected source for '+name)
    need(getattr(modules.get('site'),'ENABLE_USER_SITE',None) is None,'site was initialized')
    need(not set(modules).intersection(('sitecustomize','usercustomize','libero','mujoco','robosuite',
                                       'transformers_modules')), 'site, simulation or dynamic checkpoint module')
    return len(required)


class FrozenMetadata(type(metadata)):
    def __setattr__(self,name,value):
        need(name!='version','package version workaround not allowed')
        super().__setattr__(name,value)


class BeforeWeightAccess(Exception):
    pass


def images(api,utils,core):
    import numpy as np
    obs = {k:np.zeros(s,np.uint8 if len(s)==3 else np.float32) for k,s in core.FIELDS.items()}
    obs['robot0_eef_quat'][3] = 1
    obs['instruction'] = 'move the item'
    obs['agentview_image'][:,:,0] = np.arange(256,dtype=np.uint8)[:,None]
    obs['robot0_eye_in_hand_image'][:,:,2] = np.arange(256,dtype=np.uint8)[None,:]
    x,text = core.prepare(api,obs)
    need(text==obs['instruction'] and x['state'].shape==(8,),'wrong inputs')
    result = {}
    for k in ('full_image','wrist_image'):
        arr = np.asarray(utils.center_crop_image(utils.resize_image_for_policy(x[k],224)))
        need(arr.shape==(224,224,3) and arr.dtype==np.uint8 and int(arr.max())>200,'image path')
        result[k] = hashlib.sha256(arr.tobytes()).hexdigest()
    need(len(set(result.values()))==2,'collapsed cameras')
    return result


DERIVED = '8205b16956fb264841ecd8644784a0d157f87df79b17c16825dc1163433ce5d8'


def check_tail(initial,paths,modules,layer,home):
    """No front insertion or overlays. Only known, byte-verified package side effects may append."""
    need(tuple(paths[:len(initial)])==tuple(initial),'changed search order')
    kinds = []
    for entry in paths[len(initial):]:
        path = Path(entry)
        need(path.resolve(strict=True)==path and path.is_dir(),'invalid search tail')
        if path==layer/'setuptools/_vendor':
            need(any(name in modules and Path(modules[name].__file__)==layer/name/'__init__.py'
                     for name in ('setuptools','pkg_resources')),'unattributed vendor path')
            kinds.append('setuptools_vendor')
        elif path.parent==home:
            key = 'torch.distributed.nn.jit.instantiator'
            need(key in modules and Path(modules[key].__file__)==layer/'torch/distributed/nn/jit/instantiator.py'
                 and modules[key].INSTANTIATED_TEMPLATE_DIR_PATH==entry,'unattributed JIT path')
            name = '_remote_module_non_scriptable'
            target = path/(name+'.py')
            need(list(path.iterdir())==[target] and target.is_file() and not target.is_symlink()
                 and target.stat().st_nlink==1 and target.stat().st_size==2355 and
                 hashlib.sha256(target.read_bytes()).hexdigest()==DERIVED and name in modules and
                 Path(modules[name].__file__)==target,'unexpected JIT source')
            kinds.append('torch_template')
        else:
            raise ValueError('unrecognized search tail')
    need(len(kinds)==len(set(kinds)),'duplicate search tail')
    return kinds


def probe(root):
    need(sys.platform=='linux' and sys.version_info[:3]==(3,10,22) and sys.flags.isolated and sys.flags.no_site
         and sys.flags.dont_write_bytecode and sys.flags.ignore_environment,'isolated CPython required')
    home = Path.cwd()
    expected = environment(home)
    need(dict(os.environ)==expected and not any(home.iterdir()),'unclean process environment')
    prefix = root/'runtime/python'
    layer = root/'runtime/layer'
    kit = root/'assets/kit'/KIT
    repo = root/'assets/source/oft'
    fork = root/'assets/source/fork/transformers'
    need(Path(sys.executable)==prefix/'bin/python3.10' and Path(sys.prefix)==prefix and
         all(prefix in Path(p).parents and 'site-packages' not in Path(p).parts for p in sys.path),
         'host interpreter paths')
    sys.addaudithook(lambda event,args:restricted(event,args,root))
    sys.path[:0] = [str(kit),str(layer)]
    import binary449
    import external449 as ext
    sys.path[:0] = [str(repo),str(fork.parent)]
    initial_types = routes(repo,fork)
    search = tuple(sys.path)
    versions = json.loads((kit/'runtime.json').read_bytes())
    binary449.inputs()
    need(all(metadata.version(name)==item['version'] for name,item in versions['dependencies'].items()),
         'package version drift')
    metadata.__class__ = FrozenMetadata
    import torch
    need(not torch.cuda.is_initialized(),'CUDA initialized on import')
    with patch.object(torch.cuda,'is_available',return_value=False), patch.object(torch.cuda,'device_count',return_value=0):
        import transformers
        from transformers import AutoModelForVision2Seq
        api = ext.core.helper()
        missing = home/'no-weights'
        need(not missing.exists(),'unexpected checkpoint')
        with patch.object(AutoModelForVision2Seq,'from_pretrained',side_effect=BeforeWeightAccess) as cutoff:
            try:
                api.OpenVLAOFTAdapter(str(missing),repo_path=str(repo),suite=None,unnorm_key=ext.core.STATS,
                                      device='cpu',num_images_in_input=2,num_open_loop_steps=8,use_proprio=True)
            except BeforeWeightAccess:
                cutoff.assert_called_once_with(str(missing),torch_dtype=torch.bfloat16,load_in_8bit=False,
                    load_in_4bit=False,low_cpu_mem_usage=True,trust_remote_code=True)
            else:
                raise ValueError('missing pre-load stop')
        utils = sys.modules['experiments.robot.openvla_utils']
        need(utils.resize_image_for_policy.__name__=='_pil_resize_image_for_policy' and
             utils.center_crop_image.__name__=='_pil_center_crop_image','preprocessing not installed')
        image_hashes = images(api,utils,ext.core)
    n = check_origin(sys.modules,repo,fork,layer)
    platform = sys.modules['prismatic.vla.constants']
    constants = [platform.ROBOT_PLATFORM,platform.NUM_ACTIONS_CHUNK,platform.ACTION_DIM,platform.PROPRIO_DIM,
                 platform.ACTION_PROPRIO_NORMALIZATION_TYPE.value]
    need(constants==['LIBERO',8,7,8,'bounds_q99'] and transformers.__version__==versions['fork'],'platform/fork')
    need(not torch.cuda.is_initialized(),'CUDA initialized during native imports')
    extra = check_tail(search,sys.path,sys.modules,layer,home)
    del sys.path[len(search):]
    final_types = routes(repo,fork)
    need(tuple(sys.path)==search and all(metadata.version(k)==v['version']
         for k,v in versions['dependencies'].items()),'resolution changed after imports')
    need(sys.modules['tensorflow'].__file__=='/stub/tensorflow.py' and
         not transformers.utils.is_tf_available(),'unexpected TF execution')
    selected = ('torch','torchvision','tokenizers','timm','diffusers','huggingface-hub','numpy','pillow')
    return dict(python='3.10.22',versions={k:metadata.version(k) for k in selected},fork=transformers.__version__,
                verified_distributions=62,checked_modules=n,platform=constants,synthetic_pil=image_hashes,
                derived_search_tail=extra,route_types=[initial_types,final_types],
                cutoff_calls=cutoff.call_count,cuda_initialized=False,checkpoint_loaded=False,issued=0)


if __name__=='__main__':
    root = Path(sys.argv[1])
    sys.argv = ['oft-import-libero']
    with contextlib.redirect_stdout(sys.stderr):
        result = probe(root)
    print(json.dumps(result,sort_keys=True))
