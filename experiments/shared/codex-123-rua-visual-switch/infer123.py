"""Isolated RGB-only worker. No access to the landing labels or question roster over this wire."""
from __future__ import annotations

import base64
from contextlib import redirect_stdout
import hashlib
import json
import os
from pathlib import Path
import sys
import time

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/'codex-030-benchmark-execution'),str(HERE.parent/'vla-diag-multimodel-and-pace')]
import expansion_contract as contract
import route_worker


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(data):
    return json.dumps(data,allow_nan=False,sort_keys=True,separators=(',',':')).encode()


def check(flag):
    if not flag:
        raise ValueError('invalid worker conditions or data')


def code():
    root = Path(contract.__file__)
    worker = Path(route_worker.__file__)
    files = [Path(__file__),root,worker,root.with_name('expansion_pins.json'),worker.with_name('router8_pin.json')]
    return {p.name:digest(p.read_bytes().replace(b'\r\n',b'\n')) for p in files}


def unpack(payload):
    row = json.loads(payload)
    check(set(row)=={'text','rgb'} and encode(row)==payload and 0<len(row['text'])<=1000 and
          type(row['text']) is str and type(row['rgb']) is str)
    rgb = np.frombuffer(base64.b64decode(row['rgb'],validate=True),np.uint8).reshape(2,256,256,3)
    return digest(row['rgb'].encode()),row['text'],rgb


def synthetic():
    return encode(dict(rgb=base64.b64encode(bytes([17])*(2*256*256*3)).decode(),
                       text='Which letter is first in the alphabet? Answer A or B only.'))


def serve(size,checkpoint,channel):
    check(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and os.environ.get('HF_HUB_OFFLINE')=='1')
    root = Path(checkpoint).resolve(strict=True)
    if size=='2b':
        check({p.name for p in root.iterdir()}==set(contract.PINS['qwen']['files']) and
              not any(p.is_symlink() for p in root.iterdir()))
        pin = contract.verify_snapshot(root,'qwen')
    else:
        check(size=='8b')
        pin = route_worker.verify_8b(root)
    import torch
    import transformers
    from transformers import AutoProcessor, Qwen3VLForConditionalGeneration
    from PIL import Image
    check(torch.cuda.device_count()==0 and torch.get_num_threads()==8)
    processor = AutoProcessor.from_pretrained(root,local_files_only=True)
    model = Qwen3VLForConditionalGeneration.from_pretrained(root,local_files_only=True,use_safetensors=True,
        dtype=torch.bfloat16,attn_implementation='sdpa').eval()
    check(model.device.type=='cpu' and model.dtype==torch.bfloat16)

    @torch.inference_mode()
    def decide(raw):
        query,text,views = unpack(raw)
        start = time.perf_counter_ns()
        content = [{'type':'image'},{'type':'image'},{'type':'text','text':text}]
        template = processor.apply_chat_template([{'role':'user','content':content}],
                                                  tokenize=False,add_generation_prompt=True)
        batch = processor(text=[template],images=[Image.fromarray(v) for v in views],return_tensors='pt')
        output = model.generate(**batch,max_new_tokens=12,do_sample=False,num_beams=1)
        n = batch.input_ids.shape[1]
        suffix = output[0,n:]
        decoded = processor.decode(suffix,skip_special_tokens=True)
        elapsed = (time.perf_counter_ns()-start)/1e6
        check(not {'mujoco','libero','robosuite','panel123','vla_diag_rua_visual'}.intersection(sys.modules))
        button = decoded.strip()
        return dict(query=query,prompt=digest(text.encode()),request=digest(raw),
                    button=button if button in ('A','B') else 'INVALID',input_tokens=n,tokens=len(suffix),
                    ms=elapsed,response=digest(encode([suffix.tolist(),decoded])))

    def send(obj):
        channel.write(encode(obj)+b'\n')
        channel.flush()

    for _ in range(2):
        decide(synthetic())
    checks = [decide(synthetic()) for _ in range(2)]
    send(dict(pin=pin,torch=torch.__version__,transformers=transformers.__version__,device='cpu',threads=8,
              dtype='bfloat16',decoder='greedy_sdpa',warmups=2,checks=checks,max_new_tokens=12,code=code()))
    while line := sys.stdin.buffer.readline(530001):
        check(line.endswith(b'\n') and len(line)<=530000)
        send(decide(line[:-1]))


if __name__=='__main__':
    channel = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        serve(sys.argv[1],sys.argv[2],channel)
