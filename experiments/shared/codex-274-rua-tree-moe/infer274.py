"""Isolated Tree-40 peer. No simulator, scoring code, private host or branch bank."""
import base64
from contextlib import redirect_stdout
import hashlib
import json
import os
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
SNAPSHOT = 'da470b15a01a6e7e8781ea3e3660d841f2cc2d1e969e264f04df12dfd3c65a20'
MENU = (('PUDDING','CHEESE'),('PLATE','BASKET'),('RETRY','RETRACT'),('DONE','FAILED'))
LIMITS = (12,12,32,12)
SIZE = 256*256*3


def need(ok,why):
    if not ok:
        raise ValueError(why)


def encode(x):
    return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def pin(x):
    return sha(encode(x))


def synthetic():
    return encode(dict(text='Which package should be picked up? Reply with PUDDING.',
                       rgb=base64.b64encode(bytes(2*SIZE)).decode()))


def split(packet):
    doc = json.loads(packet)
    need(encode(doc)==packet and set(doc)=={'text','rgb'} and type(doc['text']) is str,'extra packet data')
    text = doc['text']
    rgb = base64.b64decode(doc['rgb'],validate=True)
    need(0<len(text)<=3000 and len(rgb)==2*SIZE,'wrong packet size')
    key = sha(b''.join(hashlib.sha256(v).digest() for v in (text.encode(),rgb[:SIZE],rgb[SIZE:])))
    return key,text,rgb


def unpack(packet):
    key,text,rgb = split(packet)
    labels = ('Which package should be picked up?', 'Where should the robot now attempt placement?',
              'Inspect the gripper now.', 'Inspect the final scene.')
    stages = [i for i,mark in enumerate(labels) if mark in text]
    need(len(stages)==1 and (packet==synthetic() or ('Original instruction:' in text and
         'User update:' in text and 'Tools requested:' in text and 'Current gripper opening:' in text)),
         'unexpected decision')
    return stages[0],key,text,rgb


def snapshot():
    spec = json.loads((HERE/'snapshot.json').read_bytes())
    need(pin(spec)==SNAPSHOT and len(spec['files'])==23,'different snapshot')
    return spec


def verify_files(root,files):
    need(root.is_dir() and not root.is_symlink() and {p.name for p in root.iterdir()}==set(files),
         'not a complete snapshot')
    for name,(size,oid) in files.items():
        path = root/name
        need(path.is_file() and not path.is_symlink() and path.stat().st_size==size,'wrong source size')
        h = hashlib.sha256() if len(oid)==64 else hashlib.sha1(f'blob {size}\0'.encode())
        with path.open('rb') as stream:
            for block in iter(lambda:stream.read(8<<20),b''):
                h.update(block)
        need(h.hexdigest()==oid,'changed snapshot file')


def verify(root):
    spec = snapshot()
    verify_files(root,spec['files'])
    config = json.loads((root/'config.json').read_bytes())
    index = json.loads((root/'model.safetensors.index.json').read_bytes())
    need(config['architectures']==['Qwen3VLMoeForConditionalGeneration'] and
         set(index['weight_map'].values())=={k for k in spec['files'] if k.endswith('.safetensors')},
         'wrong model or shard set')
    return spec['revision']


def profile():
    spec = snapshot()
    return dict(model=spec['revision'],sources={'infer274.py':sha(Path(__file__).read_bytes().replace(b'\r\n',b'\n')),
                'snapshot.json':sha(encode(spec)+b'\n')},torch='2.11.0+cu128',transformers='4.57.6',
                device='cpu',threads=8,dtype='bfloat16',decoder='greedy_sdpa',warmups=2,
                limits=list(LIMITS),menu=[list(x) for x in MENU],architecture='Qwen3VLMoeForConditionalGeneration')


def serve(weights,out,channel,spec,validate,decode):
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and os.environ.get('HF_HUB_OFFLINE')=='1'
         and os.environ.get('TRANSFORMERS_OFFLINE')=='1','offline, GPU-hidden CPU only')
    out.mkdir()
    need(validate(weights)==spec['model'],'different weights')
    import torch
    import transformers
    from PIL import Image
    from transformers import AutoProcessor
    need(torch.cuda.device_count()==0 and torch.get_num_threads()==spec['threads']==8 and
         torch.__version__==spec['torch'] and transformers.__version__==spec['transformers'],'runtime drift')
    need(spec['architecture'] in ('Qwen3VLMoeForConditionalGeneration','Qwen3VLForConditionalGeneration'),
         'unsupported architecture')
    model_class = getattr(transformers,spec['architecture'])
    processor = AutoProcessor.from_pretrained(weights,local_files_only=True,trust_remote_code=False)
    model = model_class.from_pretrained(weights,local_files_only=True,use_safetensors=True,
                   dtype=torch.bfloat16,attn_implementation='sdpa').eval()
    need(all(p.device.type=='cpu' for p in model.parameters()) and model.dtype==torch.bfloat16,'wrong device')

    @torch.inference_mode()
    def decide(packet):
        stage,key,text,rgb = decode(packet)
        start = time.perf_counter_ns()
        content = [{'type':'image'},{'type':'image'},{'type':'text','text':text}]
        template = processor.apply_chat_template([{'role':'user','content':content}],
                                                  tokenize=False,add_generation_prompt=True)
        views = [Image.frombytes('RGB',(256,256),b) for b in (rgb[:SIZE],rgb[SIZE:])]
        batch = processor(text=[template],images=views,return_tensors='pt')
        output = model.generate(**batch,max_new_tokens=spec['limits'][stage],do_sample=False,num_beams=1)
        n = batch.input_ids.shape[1]
        suffix = output[0,n:]
        raw = processor.decode(suffix,skip_special_tokens=True)
        elapsed = time.perf_counter_ns()-start
        word = raw.strip().upper()
        need(not {'mujoco','libero','robosuite','vla_diag_rua_tree','vla_diag_rua_clarify'}.intersection(sys.modules),
             'environment or host in worker')
        return dict(stage=stage,question=key,answer=word if word in spec['menu'][stage] else 'INVALID',
                    prompt=sha(text.encode()),packet=sha(packet),input_tokens=n,tokens=len(suffix),local_ns=elapsed,
                    response=pin([suffix.tolist(),raw]))

    for _ in range(spec['warmups']):
        decide(synthetic())
    checks = [decide(synthetic()) for _ in range(2)]
    anchor = [{k:v for k,v in r.items() if k!='local_ns'} for r in checks]
    need(anchor[0]==anchor[1],'unstable synthetic checks')
    if 'synthetic' in spec:
        need(pin(anchor[0])==spec['synthetic'],'changed synthetic anchor')
    expected = os.environ.get('RUA_GATE_ANCHOR')
    if expected is not None:
        need(pin(anchor[0])==expected,'different preflight')
    with (out/'gate.json').open('xb') as f:
        f.write(encode(dict(profile=spec,checks=checks))+b'\n')
    seen = set()
    with (out/'calls.jsonl').open('xb') as f:
        while line := sys.stdin.buffer.readline(530001):
            need(line.endswith(b'\n') and len(line)<=530000,'oversized message')
            packet = line[:-1]
            stage,key,_,_ = decode(packet)
            need(key not in seen and packet!=synthetic(),'unexpected repeated input')
            seen.add(key)
            row = decide(packet)
            f.write(encode(row)+b'\n')
            f.flush()
            channel.write(encode(dict(question=key,answer=row['answer']))+b'\n')
            channel.flush()


if __name__=='__main__':
    channel = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        serve(Path(sys.argv[1]),Path(sys.argv[2]),channel,profile(),verify,unpack)
