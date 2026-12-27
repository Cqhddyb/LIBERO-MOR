"""Example real Tree-40 worker: no evaluator, simulator, hidden condition or answer table."""
from __future__ import annotations

import argparse
import base64
from contextlib import redirect_stdout
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import time

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'vla-diag-multimodel-and-pace'))
import expansion_contract as contract

REV = '89644892e4d85e24eaac8bacfd4f463576704203'
LIMITS = (12,12,32,12)
WORDS = (('PUDDING','CHEESE'),('PLATE','BASKET'),('RETRY','RETRACT'),('DONE','FAILED'))
SIZE = 256*256*3


def need(ok,why):
    if not ok:
        raise ValueError(why)


def encode(obj):
    return json.dumps(obj,separators=(',',':'),allow_nan=False,sort_keys=True).encode()


def sha(data):
    return sha256(data).hexdigest()


def profile():
    paths = [Path(__file__),Path(contract.__file__),Path(contract.__file__).with_name('expansion_pins.json')]
    return dict(model=REV,torch='2.11.0+cu130',transformers='4.57.6',device='cpu',threads=8,
                dtype='bfloat16',decoder='greedy_sdpa',warmups=2,limits=list(LIMITS),
                sources={p.name:sha(p.read_bytes().replace(b'\r\n',b'\n')) for p in paths})


def unpack(packet):
    doc = json.loads(packet)
    need(encode(doc)==packet and set(doc)=={'text','rgb'},'unexpected input')
    text = doc['text']
    rgb = base64.b64decode(doc['rgb'],validate=True)
    need(len(rgb)==2*SIZE,'expected two views')
    stages = [j for j,s in enumerate(('Which package should be picked up?',
              'Where should the robot now attempt placement?', 'Inspect the gripper now.',
              'Inspect the final scene.')) if s in text]
    need(len(stages)==1,'unknown decision vocabulary')
    key = sha(b''.join(sha256(v).digest() for v in (text.encode(),rgb[:SIZE],rgb[SIZE:])))
    return stages[0],key,text,np.frombuffer(rgb,dtype=np.uint8).reshape(2,256,256,3)


def synthetic():
    return encode(dict(text='Which package should be picked up? Reply with PUDDING.',
                       rgb=base64.b64encode(bytes(2*SIZE)).decode()))


def serve(checkpoint,out,channel):
    out.mkdir()
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and os.environ.get('HF_HUB_OFFLINE')=='1','offline CPU only')
    root = checkpoint.resolve(strict=True)
    need({p.name for p in root.iterdir()}==set(contract.PINS['qwen']['files']) and
         not any(p.is_symlink() for p in root.iterdir()) and contract.verify_snapshot(root,'qwen')==REV,
         'unexpected snapshot')
    import torch
    import transformers
    from PIL import Image
    from transformers import AutoProcessor, Qwen3VLForConditionalGeneration
    settings = profile()
    need(torch.cuda.device_count()==0 and torch.get_num_threads()==8 and
         torch.__version__==settings['torch'] and transformers.__version__==settings['transformers'],'wrong stack')
    processor = AutoProcessor.from_pretrained(root,local_files_only=True)
    model = Qwen3VLForConditionalGeneration.from_pretrained(root,local_files_only=True,
        use_safetensors=True,dtype=torch.bfloat16,attn_implementation='sdpa').eval()
    need(model.device.type=='cpu' and model.dtype==torch.bfloat16,'wrong placement')

    @torch.inference_mode()
    def decide(packet):
        stage,key,text,views = unpack(packet)
        start = time.perf_counter_ns()
        content = [{'type':'image'},{'type':'image'},{'type':'text','text':text}]
        template = processor.apply_chat_template([{'role':'user','content':content}],
                                                  tokenize=False,add_generation_prompt=True)
        batch = processor(text=[template],images=[Image.fromarray(v) for v in views],return_tensors='pt')
        output = model.generate(**batch,max_new_tokens=LIMITS[stage],do_sample=False,num_beams=1)
        n = batch.input_ids.shape[1]
        suffix = output[0,n:]
        raw = processor.decode(suffix,skip_special_tokens=True)
        ns = time.perf_counter_ns()-start
        word = raw.strip().upper()
        need(not {'mujoco','libero','robosuite','vla_diag_rua_tree'}.intersection(sys.modules),'not isolated')
        return dict(stage=stage,question=key,answer=word if word in WORDS[stage] else 'INVALID',
                    prompt=sha(text.encode()),packet=sha(packet),input_tokens=n,tokens=len(suffix),local_ns=ns,
                    response=sha(encode([suffix.tolist(),raw])))

    for _ in range(2):
        decide(synthetic())
    checks = [decide(synthetic()) for _ in range(2)]
    need(all(checks[0][k]==checks[1][k] for k in checks[0] if k!='local_ns'),'unstable gate')
    with (out/'gate.json').open('xb') as f:
        f.write(encode(dict(profile=settings,checks=checks))+b'\n')
    seen = set()
    with (out/'calls.jsonl').open('xb') as f:
        while line := sys.stdin.buffer.readline(530001):
            need(line.endswith(b'\n') and len(line)<=530000,'oversized message')
            packet = line[:-1]
            key = unpack(packet)[1]
            need(key not in seen,'duplicate model input')
            seen.add(key)
            r = decide(packet)
            f.write(encode(r)+b'\n')
            f.flush()
            channel.write(encode(dict(question=key,answer=r['answer']))+b'\n')
            channel.flush()


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('checkpoint',type=Path)
    ap.add_argument('out',type=Path)
    a = ap.parse_args()
    channel = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        serve(a.checkpoint,a.out,channel)
