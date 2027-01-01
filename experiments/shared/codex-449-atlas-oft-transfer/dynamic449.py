"""Check class resolution and actual preprocessing from a small verified projection, never model weights."""
import base64
import contextlib
import hashlib
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
from imports449 import need, probe, routes
sys.path.pop(0)

BASE = '14b33265ba9394e89272d82a564a75a66cc2274fd8208d4e8aa8e3d131fba99c'
CLASSES = {'OpenVLAConfig':'configuration_prismatic.py',
           'OpenVLAForActionPrediction':'modeling_prismatic.py',
           'PrismaticProcessor':'processing_prismatic.py'}
INPUTS = frozenset(CLASSES.values()) | {
    'config.json','processor_config.json','preprocessor_config.json','dataset_statistics.json',
    'added_tokens.json','special_tokens_map.json','tokenizer_config.json','tokenizer.json','tokenizer.model'}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def project(folder,payload,files):
    need(set(payload)==INPUTS,'wrong projection')
    folder.mkdir(mode=0o700)
    for name in sorted(INPUTS):
        blob = base64.b64decode(payload[name],validate=True)
        need([len(blob),sha(blob)]==files[name],'projection drift: '+name)
        with (folder/name).open('xb') as out:
            out.write(blob)
        (folder/name).chmod(0o400)


def cache_files(cache,folder,files):
    sub = cache/'transformers_modules'/folder.name
    expected = {cache/'__init__.py',sub.parent/'__init__.py',sub/'__init__.py'}
    expected.update(sub/n for n in CLASSES.values())
    need(cache.resolve(strict=True)==cache and set(cache.rglob('*'))==expected|{sub,sub.parent},'wrong dynamic cache')
    for path in expected:
        need(path.is_file() and path.resolve()==path and path.stat().st_nlink==1,'linked dynamic file')
        if path.name=='__init__.py':
            need(path.stat().st_size==0,'unexpected cache initializer')
        else:
            blob = path.read_bytes()
            need([len(blob),sha(blob)]==files[path.name] and (folder/path.name).read_bytes()==blob,
                 'different dynamic source')
    return sub


def origin(cls,expected,sub):
    need(cls.__name__==expected and Path(sys.modules[cls.__module__].__file__).resolve()==sub/CLASSES[expected],
         'model class is not from the private checkpoint projection')


def evaluate(root,payload,previous):
    import binary449 as binary
    import external449 as ext
    import numpy as np
    import torch
    from transformers.dynamic_module_utils import get_class_from_dynamic_module
    from transformers import AutoConfig, AutoProcessor
    need(binary.pin(previous)==BASE,'prior CPU import observation changed')
    files = ext.weights.manifest()['files']
    directory = Path.cwd()/'projection'
    cache = Path(os.environ['HF_MODULES_CACHE'])
    need(not os.path.lexists(cache),'reused dynamic cache')
    project(directory,payload,files)
    original = tuple(sys.path)
    opts = dict(local_files_only=True,trust_remote_code=True)
    with patch.object(torch.cuda,'is_available',return_value=False), patch.object(torch.cuda,'device_count',return_value=0):
        cfg = AutoConfig.from_pretrained(str(directory),**opts)
        model_cls = get_class_from_dynamic_module('modeling_prismatic.OpenVLAForActionPrediction',
                                                  str(directory),local_files_only=True)
        processor = AutoProcessor.from_pretrained(str(directory),**opts)
        sub = cache_files(cache,directory,files)
        origin(type(cfg),'OpenVLAConfig',sub)
        origin(model_cls,'OpenVLAForActionPrediction',sub)
        origin(type(processor),'PrismaticProcessor',sub)
        need(cfg.model_type=='openvla' and tuple(cfg.image_sizes)==(224,224) and cfg.n_action_bins==256,
             'wrong model configuration')
        images = {k:np.zeros(s,np.uint8 if len(s)==3 else np.float32) for k,s in ext.core.FIELDS.items()}
        images['instruction'] = 'move the item'
        images['robot0_eef_quat'][3] = 1
        images['agentview_image'][:,:,0] = np.arange(256,dtype=np.uint8)[:,None]
        images['robot0_eye_in_hand_image'][:,:,2] = np.arange(256,dtype=np.uint8)[None,:]
        api = sys.modules['atlas_oft449_helpers']
        utils = sys.modules['experiments.robot.openvla_utils']
        x,text = ext.core.prepare(api,images)
        keys = ('full_image','wrist_image')
        rgb = utils.prepare_images_for_vla([x[k] for k in keys],SimpleNamespace(center_crop=True))
        need({k:sha(img.tobytes()) for k,img in zip(keys,rgb,strict=True)}==previous['synthetic_pil'],
             'different image crop')
        prompt = f'In: What action should the robot take to {text.lower()}?\nOut:'
        with torch.inference_mode():
            front,wrist = [processor(prompt,img).to('cpu',dtype=torch.bfloat16) for img in rgb]
            tokens = front['input_ids']
            need(tokens.ndim==2 and tokens.shape[0]==1 and 0<tokens.shape[1]<=2048
                 and torch.equal(tokens,wrist['input_ids']) and torch.equal(front['attention_mask'],wrist['attention_mask'])
                 and bool(front['attention_mask'].all()) and tokens.dtype==torch.int64,'text differs by camera')
            pixels = torch.cat([front['pixel_values'],wrist['pixel_values']],dim=1)
            need(tuple(pixels.shape)==(1,12,224,224) and pixels.dtype==torch.bfloat16 and
                 torch.isfinite(pixels).all().item() and not torch.equal(pixels[:,:6],pixels[:,6:]),'bad dual vision tensor')
        stats = json.loads((directory/'dataset_statistics.json').read_bytes())[ext.core.STATS]['proprio']
        actual = utils.normalize_proprio(x['state'].copy(),stats)
        lo,hi = np.array(stats['q01']),np.array(stats['q99'])
        reference = np.clip(2*(x['state']-lo)/(hi-lo+1e-8)-1,-1,1)
        need(actual.shape==(8,) and np.array_equal(actual,reference) and np.isfinite(actual).all(),
             'unexpected proprio normalization')
    need(not torch.cuda.is_initialized() and tuple(sys.path)==original+(str(cache),),'device or dynamic path drift')
    routes(root/'assets'/'source/oft',root/'assets'/'source/fork/transformers')
    cache_files(cache,directory,files)
    need(set(directory.iterdir())=={directory/n for n in INPUTS} and all(
         sha((directory/n).read_bytes())==files[n][1] for n in INPUTS),'projection changed')
    return dict(cpu_imports=BASE,checked_files=len(INPUTS),classes=CLASSES,tokenizer=type(processor.tokenizer).__name__,
                token_shape=list(tokens.shape),token_sha256=sha(tokens.numpy().tobytes()),image_shape=list(pixels.shape),
                tensor_sha256=sha(pixels.view(torch.int16).numpy().tobytes()),stats_key=ext.core.STATS,
                normalized_state_dims=8,cuda_initialized=False,model_instantiated=False,issued=0)


if __name__=='__main__':
    root = Path(sys.argv[1])
    encoded_projection = json.load(sys.stdin)
    sys.argv = ['oft-dynamic-libero']
    with contextlib.redirect_stdout(sys.stderr):
        result = evaluate(root,encoded_projection,probe(root))
    print(json.dumps(result,sort_keys=True))
