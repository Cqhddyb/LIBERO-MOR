"""Data-only Qwen3-VL-8B worker. TRAY is the only legal non-plate destination here."""
from __future__ import annotations

from contextlib import redirect_stdout
import json
import math
import os
from pathlib import Path
import re
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-116-rua-live-takeover'))
import infer116 as parent
from infer116 import wire, control, LIMITS, verify_8b

OPTIONS = (wire.OPTIONS[0],('PLATE','TRAY'),wire.OPTIONS[2],wire.OPTIONS[3])


def translate(text):
    return text.replace('basket','wooden tray').replace('BASKET','TRAY')


def visible(meta):
    wire.text(meta)
    return dict(meta,instruction=translate(meta['instruction']),history=list(map(translate,meta['history'])))


def internal(word):
    # Never accept the old enum on the public API, even though the simulation transport uses it.
    wire.require(word!='BASKET','old destination is not available')
    return 'BASKET' if word=='TRAY' else word


def original(meta):
    m = dict(meta,instruction=meta['instruction'].replace('wooden tray','basket'),
             history=[internal(k) for k in meta['history']])
    wire.require(visible(m)==meta,'not a tray instruction')
    return m


def prompt(meta):
    text = translate(parent.prompt(original(meta),'alias'))
    wire.require('basket' not in text.lower(),'legacy name in user-visible prompt')
    return text


def packet(raw):
    wire.unpack(raw)
    x = json.loads(raw)
    return wire.encode(dict(meta=visible(x['meta']),rgb=x['rgb']))


def unpack(value):
    x = json.loads(value)
    wire.require(set(x)=={'meta','rgb'} and wire.encode(x)==value,'noncanonical visible fields')
    raw = wire.encode(dict(meta=original(x['meta']),rgb=x['rgb']))
    stage,_,rgb = wire.unpack(raw)
    return stage,wire.digest(raw),prompt(x['meta']),rgb


def parse(k,text):
    if k==2:
        return control.decode(text,'alias')
    word = text.strip().upper()
    return (word if word in OPTIONS[k] else 'INVALID'),None


def sources():
    return {**parent.sources(),Path(__file__).name:wire.digest(Path(__file__).read_bytes().replace(b'\r\n',b'\n'))}


def verify(call,k,meta,rgb,legacy):
    h = wire.digest
    r = call['reply']
    wire.require(set(call)=={'reply','legacy','rgb','meta','prompt','input_tokens'} and
                 call['meta']==h(wire.encode(meta)) and call['prompt']==h(prompt(meta).encode()) and
                 call['rgb']==rgb and call['legacy']==legacy and type(call['input_tokens']) is int and
                 call['input_tokens']>0 and k==meta['stage'],'wrong prompt, image or history')
    wire.require(set(r)=={'query','choice','vector','tokens','ms','response'} and
                 all(re.fullmatch('[0-9a-f]{64}',x) for x in (r['query'],r['response'],legacy,*rgb)) and len(rgb)==2 and
                 r['choice'] in (*OPTIONS[k],'INVALID') and type(r['tokens']) is int and 0<r['tokens']<=LIMITS[k] and
                 type(r['ms']) is float and 0<r['ms'] and math.isfinite(r['ms']) and
                 wire.encode(r['vector'])==wire.encode(list(control.OPEN) if r['choice']=='RETRY' else None),
                 'invalid reply')


def sim_reply(call):
    r = call['reply']
    return dict(r,query=call['legacy'],choice=internal(r['choice']))


def serve(checkpoint,channel):
    wire.require(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and os.environ.get('HF_HUB_OFFLINE')=='1')
    revision = verify_8b(checkpoint)
    import torch, transformers
    from PIL import Image
    from transformers import AutoProcessor,Qwen3VLForConditionalGeneration
    wire.require(torch.cuda.device_count()==0 and torch.get_num_threads()==8 and
                 torch.__version__=='2.11.0+cu128' and transformers.__version__=='4.57.6')
    processor = AutoProcessor.from_pretrained(checkpoint,local_files_only=True)
    model = Qwen3VLForConditionalGeneration.from_pretrained(checkpoint,local_files_only=True,
          use_safetensors=True,dtype=torch.bfloat16,attn_implementation='sdpa').eval()
    wire.require(model.device.type=='cpu' and model.dtype==torch.bfloat16)

    @torch.inference_mode()
    def decide(payload):
        k,legacy,text,views = unpack(payload)
        start = time.perf_counter_ns()
        content = [{'type':'image'},{'type':'image'},{'type':'text','text':text}]
        template = processor.apply_chat_template([{'role':'user','content':content}],tokenize=False,add_generation_prompt=True)
        batch = processor(text=[template],images=[Image.fromarray(v) for v in views],return_tensors='pt')
        result = model.generate(**batch,max_new_tokens=LIMITS[k],do_sample=False,num_beams=1)
        n = batch.input_ids.shape[1]
        suffix = result[0,n:]
        answer = processor.decode(suffix,skip_special_tokens=True)
        ms = (time.perf_counter_ns()-start)/1e6
        wire.require(not {'mujoco','robosuite','libero','pose_controls','gate175'}&sys.modules.keys())
        choice,vector = parse(k,answer)
        h = wire.digest
        return dict(legacy=legacy,rgb=[h(v.tobytes()) for v in views],prompt=h(text.encode()),
                    meta=h(wire.encode(json.loads(payload)['meta'])),input_tokens=n,
                    reply=dict(query=h(payload),choice=choice,vector=vector,tokens=len(suffix),ms=ms,
                               response=h(wire.encode([suffix.tolist(),answer]))))

    def send(doc):
        channel.write(wire.encode(doc)+b'\n')
        channel.flush()

    for _ in range(2):
        decide(packet(wire.synthetic(0)))
    checks = [decide(packet(wire.synthetic(k))) for k in (1,2,1,2)]
    send(dict(pin=revision,sources=sources(),torch=torch.__version__,transformers=transformers.__version__,
              threads=8,device='cpu',dtype='bfloat16',decoder='greedy_sdpa',warmups=2,checks=checks,limits=list(LIMITS)))
    while line := sys.stdin.buffer.readline(530001):
        wire.require(line.endswith(b'\n') and len(line)<=530000)
        send(decide(line[:-1]))


if __name__=='__main__':
    stream = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        serve(sys.argv[1],stream)
