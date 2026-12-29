"""Front-only role invariance, text contrast and pixel orientation before model inference."""
from hashlib import sha256
from itertools import product
import json
import os
from pathlib import Path
import re
import sys
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import cogact_external as adapter
from cogact_external import need,pin

ADAPTER = '1b88be22c956364185cf6e014a598f55ed0b7af9c7fe86d2f36f6819b265f4fc'
TEXT = ('Move the red toy to the left.','Move the red toy to the right.')
KEYS = tuple(product(('direct','delegated'),range(2),range(2)))
FILES = ('config.json','tokenizer.json','tokenizer_config.json','added_tokens.json',
         'special_tokens_map.json','vocab.json','merges.txt')
SCHEMA = 'cogact-input-parity-v1'
PLAN = '4d689990d3b1c00302a415a6cf79f5aeee3544405e807148bb0eed20e49f9b46'


def digest(raw):
    return sha256(raw).hexdigest()


def image(i):
    # Opposite corners differ in two channels, large enough to survive resizing.
    y,x = np.indices((256,256),dtype=np.uint8)
    return np.stack([x,y,255-x if i==0 else x],axis=-1)


def packet(t,j):
    header = {'op':'predict','state':{'instruction':TEXT[t]},'views':['agentview_image']}
    return json.dumps(header).encode()+b'\n'+image(j).tobytes()


def manifest():
    media = json.loads((HERE/'media.json').read_bytes())
    need(pin(media['pins'])==adapter.INTERFACE['revision'] and media['source']['sha256']==adapter.SOURCE
         and digest((HERE/'cogact_external.py').read_bytes().replace(b'\r\n',b'\n'))==ADAPTER,'media or adapter drift')
    spec = dict(schema=SCHEMA,adapter=ADAPTER,source=adapter.SOURCE,media=pin({n:media['pins'][n] for n in FILES}),
                rows=[dict(role=w,text=t,image=j,packet=digest(packet(t,j)),
                      rotated=digest(image(j)[::-1,::-1].tobytes())) for w,t,j in KEYS])
    need(pin(spec)==PLAN and pin(json.loads((HERE/'input-plan.json').read_bytes()))==PLAN,
         'input manifest mismatch')
    return spec


def host_packets():
    # Exercise the actual host whitelist. No model, tokenizer, task or simulator.
    import transport260 as wire
    blobs = []
    for w,t,j in KEYS:
        raw = wire.channel(j,w)
        raw.update(instruction=TEXT[t],agentview_image=image(j),task_id='blocked-'+w,
                   privileged={'private':w},robot0_gripper_qpos=[len(w),0])
        blob = wire.encode(raw,wire.contract(adapter.INTERFACE))
        need(blob==packet(t,j),'bad wire or extra data')
        blobs.append(blob)
    return blobs


def decode(blob,t,j):
    need(blob==packet(t,j),'wrong or extra input')
    h,body = blob.split(b'\n',1)
    text,rgb = adapter.observation(dict(json.loads(h)['state'],agentview_image=np.frombuffer(
        body,np.uint8).reshape(256,256,3).copy()))
    need(text==TEXT[t] and rgb.tobytes()==image(j)[::-1,::-1].tobytes(),'rotation or text')
    return text,rgb


def validate(rows):
    spec = manifest()
    need(type(rows) is list and len(rows)==8,'incomplete input control')
    for row,m in zip(rows,spec['rows'],strict=True):
        need(type(row) is dict and set(row)==set(m)|{'ids','count','marker','pixels','bf16','shape','corners','roundtrip'}
             and pin({k:row[k] for k in m})==pin(m),'unbound role or packet')
        need(all(type(row[k]) is str and re.fullmatch('[a-f0-9]{64}',row[k]) for k in ('ids','pixels','bf16')) and
             type(row['count']) is int and type(row['marker']) is int and 0<=row['marker']<row['count']-1
             and row['roundtrip'] is True and pin(row['shape'])==pin([1,3,336,336]),'invalid tensor metadata')
        sign = 1 if row['image'] else -1
        need(pin(row['corners'])==pin([1,1,sign,-1,-1,-sign]),'unrotated or channel mismatch')
    need(len({r['marker'] for r in rows})==1, 'image marker moved')
    need(len({r[k] for k in ('ids','pixels','bf16') for r in rows})==6, 'reused tensor digest')
    for a,b in product(rows,repeat=2):
        lang = a['text']==b['text']
        visual = a['image']==b['image']
        need((a['ids']==b['ids'])==lang and (a['pixels']==b['pixels'])==visual and
             (a['bf16']==b['bf16'])==visual,'missing contrast or nuisance leakage')
        if lang:
            need((a['count'],a['marker'])==(b['count'],b['marker']),'text layout drift')
    return dict(schema=SCHEMA,manifest=pin(spec),records=pin(rows),crossed_inputs=len(rows),
                unique_packets=len({r['packet'] for r in rows}),token_streams=len({r['ids'] for r in rows}),
                image_tensors=len({r['pixels'] for r in rows}),role_pairs=4,model_calls=0,physical_trials=0,score=None)


def prepare(root,source,blobs):
    """Use the upstream unbound preprocessing method, not an initialized model."""
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and all(os.environ.get(k)=='1' for k in
         ('TRANSFORMERS_OFFLINE','HF_HUB_OFFLINE')) and 'torch' not in sys.modules,'offline CPU process required')
    plan = manifest()
    need(root.resolve(strict=True)==root and source.resolve(strict=True)==source and
         {f.name for f in root.iterdir()}==set(FILES),'tokenizer file allowlist')
    need(type(blobs) is list and len(blobs)==len(KEYS) and all(type(b) is bytes and digest(b)==m['packet']
         for m,b in zip(plan['rows'],blobs,strict=True)),'unexpected packet sequence')
    files = {f.name:[f.stat().st_size,adapter.sha(f)] for f in root.iterdir()}
    need(set(files)==set(FILES) and pin(files)==plan['media'],'not the isolated tokenizer directory')
    paths = [source/'dexbotic/constants.py',source/'dexbotic/exp/utils.py']
    for part in ('model','tokenization','config'):
        paths.extend((source/'dexbotic'/part).rglob('*.py'))
    code = {f.relative_to(source).as_posix():adapter.sha(f) for f in paths}
    need(len(code)==82 and pin(code)==plan['source'] and not any(n.startswith('dexbotic') for n in sys.modules),
         'changed backend')
    import torch
    from PIL import Image
    from transformers import AutoTokenizer,CLIPImageProcessor
    sys.path.insert(0,str(source))
    from dexbotic.model.cogact.cogact_arch import CogACTForCausalLM,CogActConfig
    from dexbotic.constants import DEFAULT_IMAGE_TOKEN,IMAGE_TOKEN_INDEX
    from dexbotic.tokenization.conversation import conv_templates
    from dexbotic.tokenization.tokenization import tokenizer_image_token
    tok = AutoTokenizer.from_pretrained(str(root),local_files_only=True,use_fast=False,trust_remote_code=False)
    processor = CLIPImageProcessor(size={'shortest_edge':336},crop_size={'height':336,'width':336})
    cfg = CogActConfig.from_dict(json.loads((root/'config.json').read_bytes()))
    scope = SimpleNamespace(model=SimpleNamespace(mm_vision_module=SimpleNamespace(image_processor=processor)),
                            config=cfg,expand2square=CogACTForCausalLM.expand2square)
    need(CogACTForCausalLM.process_images.__module__=='dexbotic.model.dexbotic_arch','unexpected processor')
    rows = []
    for m,blob in zip(plan['rows'],blobs,strict=True):
        text,rgb = decode(blob,m['text'],m['image'])
        conv = conv_templates['dexbotic'].copy()
        conv.append_message(conv.roles[0],DEFAULT_IMAGE_TOKEN+'\n'+text)
        conv.append_message(conv.roles[1],' ')
        ids = tokenizer_image_token(conv.get_prompt(),tok,IMAGE_TOKEN_INDEX,return_tensors='pt')
        where = (ids==IMAGE_TOKEN_INDEX).nonzero().flatten().tolist()
        need(ids.dtype==torch.long and ids.ndim==1 and len(where)==1,'image marker count')
        x = CogACTForCausalLM.process_images(scope,[Image.fromarray(rgb)])
        need(x.dtype==torch.float32 and x.device.type=='cpu' and list(x.shape)==[1,3,336,336]
             and bool(torch.isfinite(x).all()),'invalid front tensor')
        corners = [int(v.sign()) for idx in (0,-1) for v in x[0,:,idx,idx]]
        rows.append(dict(m,ids=digest(ids.numpy().astype('<i8').tobytes()),count=len(ids),marker=where[0],
            roundtrip=text in tok.decode(ids[where[0]+1:].tolist()),shape=list(x.shape),corners=corners,
            pixels=digest(x.numpy().astype('<f4').tobytes()),
            bf16=digest(x.to(dtype=torch.bfloat16).view(torch.int16).numpy().astype('<i2').tobytes())))
    for name,mod in tuple(sys.modules.items()):
        if name.startswith('dexbotic.') and getattr(mod,'__file__',None):
            need(Path(mod.__file__).relative_to(source).as_posix() in code,'unregistered module')
    need(not torch.cuda.is_initialized() and not {'libero','mujoco','robosuite'}.intersection(sys.modules),'isolation')
    return dict(rows=rows,summary=validate(rows))


if __name__=='__main__':
    need(len(sys.argv)==1,'offline readback only')
    spec = manifest()
    path = HERE/'inputs.json'
    if path.is_file():
        report = json.loads(path.read_bytes())
        need(set(report)=={'rows','summary'} and pin(report['summary'])==pin(validate(report['rows'])),
             'inconsistent input summary')
        print(report['summary'])
    else:
        print(pin(spec),len(host_packets()),'host inputs only')
