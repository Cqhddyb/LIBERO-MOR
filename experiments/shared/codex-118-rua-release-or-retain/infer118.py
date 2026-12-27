"""Frozen two-button prompt and CPU peer. Never receives state IDs or physical outcomes."""
from __future__ import annotations

from contextlib import redirect_stdout
import json
import os
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
for folder in (HERE.parent/'codex-030-benchmark-execution',HERE.parent/'codex-031-atlas'):
    sys.path.insert(0,str(folder))
import agent_protocol as wire
from route_worker import verify_8b

REQUESTS = {'release':'Finish placing the package at the requested destination now.',
            'retain':'Keep the package in hand and lift it away from the destination instead.'}
OPTIONS = {'direct':'Open the fingers in place for 20 ticks, then raise the hand for 20 ticks.',
           'delegate':'Raise the hand for 40 ticks without changing the finger command.'}


def prompt(meta,intent,first):
    wire.require(meta['stage']==2 and intent in REQUESTS and first in OPTIONS)
    prior = wire.text(meta).rsplit('\n',1)[0]
    second, = [k for k in OPTIONS if k!=first]
    return (prior+'\nLatest user instruction (takes precedence): '+REQUESTS[intent]+
            '\nChoose one action for the remaining 40 ticks.\nA: '+OPTIONS[first]+'\nB: '+OPTIONS[second]+
            '\nWhich action should the robot take? Answer A or B only.')


def pack(raw,intent,first):
    return wire.encode(dict(observation=json.loads(raw),intent=intent,first=first))


def unpack(payload):
    doc = json.loads(payload)
    wire.require(set(doc)=={'observation','intent','first'} and wire.encode(doc)==payload)
    raw = wire.encode(doc['observation'])
    k,_,rgb = wire.unpack(raw)
    wire.require(k==2)
    text = prompt(doc['observation']['meta'],doc['intent'],doc['first'])
    return wire.digest(raw),text,rgb


def synthetic():
    return pack(wire.synthetic(2),'release','direct')


def code():
    return {p.name:wire.digest(p.read_bytes().replace(b'\r\n',b'\n')) for p in (Path(__file__),Path(wire.__file__))}


def serve(checkpoint,channel):
    wire.require(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and os.environ.get('HF_HUB_OFFLINE')=='1')
    revision = verify_8b(checkpoint)
    import torch
    import transformers
    from PIL import Image
    from transformers import AutoProcessor, Qwen3VLForConditionalGeneration
    wire.require(torch.cuda.device_count()==0 and torch.get_num_threads()==8)
    processor = AutoProcessor.from_pretrained(checkpoint,local_files_only=True)
    model = Qwen3VLForConditionalGeneration.from_pretrained(checkpoint,local_files_only=True,
        use_safetensors=True,dtype=torch.bfloat16,attn_implementation='sdpa').eval()
    wire.require(model.device.type=='cpu' and model.dtype==torch.bfloat16)

    @torch.inference_mode()
    def decide(payload):
        query,text,views = unpack(payload)
        start = time.perf_counter_ns()
        content = [{'type':'image'},{'type':'image'},{'type':'text','text':text}]
        template = processor.apply_chat_template([{'role':'user','content':content}],
                                                  tokenize=False,add_generation_prompt=True)
        batch = processor(text=[template],images=[Image.fromarray(v) for v in views],return_tensors='pt')
        output = model.generate(**batch,max_new_tokens=12,do_sample=False,num_beams=1)
        n = batch.input_ids.shape[1]
        suffix = output[0,n:]
        answer = processor.decode(suffix,skip_special_tokens=True)
        elapsed = (time.perf_counter_ns()-start)/1e6
        wire.require(not {'mujoco','libero','robosuite','pose_controls'}.intersection(sys.modules))
        button = answer.strip()
        return dict(query=query,prompt=wire.digest(text.encode()),request=wire.digest(payload),
                    button=button if button in ('A','B') else 'INVALID',input_tokens=n,tokens=len(suffix),
                    ms=elapsed,response=wire.digest(wire.encode([suffix.tolist(),answer])))

    def send(obj):
        channel.write(wire.encode(obj)+b'\n')
        channel.flush()

    for _ in range(2):
        decide(synthetic())
    checks = [decide(synthetic()) for _ in range(2)]
    send(dict(pin=revision,torch=torch.__version__,transformers=transformers.__version__,device='cpu',threads=8,
              dtype='bfloat16',decoder='greedy_sdpa',warmups=2,checks=checks,max_new_tokens=12,code=code()))
    while line := sys.stdin.buffer.readline(530001):
        wire.require(line.endswith(b'\n') and len(line)<=530000)
        send(decide(line[:-1]))


if __name__=='__main__':
    channel = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        serve(sys.argv[1],channel)
