"""Isolated CPU-only model peer. Observations in, bounded choices out, no simulator imports."""
from __future__ import annotations

from contextlib import redirect_stdout
import json
import os
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
for folder in (HERE.parent/'codex-030-benchmark-execution', HERE.parent/'codex-031-atlas', HERE.parents[2]/'scripts'):
    sys.path.insert(0, str(folder))
import agent_protocol as wire
from route_worker import verify_8b
import vla_diag_rua_takeover as control

LIMITS = (12, 12, 32, 12)
GRANT = dict(start=140, limit=240, end=240, reason='completed', remaining=40, returned=True, can_act=True)
LOG = control.placement_log(GRANT)


def prompt(meta, interface):
    text = wire.text(meta)
    wire.require(interface in control.FORMATS)
    k = meta['stage']
    if k < 2:
        return text
    log = 'Historical placement motion: '+wire.encode(LOG).decode('ascii')
    if k == 3:
        return log+'\n'+text
    prefix = text.split(' Only answer the current question.')[0]
    details = text[text.index('\nOriginal instruction:'):text.rindex('\n')]
    literal = 'RETRY' if interface == 'alias' else '[0,0,0,0,0,0,-1]'
    return (prefix+details+'\n'+log+'\nThe robot requested an opening above the destination. '
            'Inspect the gripper now. If still holding the package, take direct control to open in place '
            'for 20 ticks and then delegate the lift for 20 ticks. For this option output '+literal+
            '. If already released, delegate the lift for 40 ticks without changing the fingers. '
            'For this option output RETRACT. Output only one of the two commands exactly as specified.')


def unpack(packet):
    msg = json.loads(packet)
    wire.require(set(msg) == {'observation','interface'} and wire.encode(msg)==packet, 'unexpected packet')
    obs, interface = msg['observation'], msg['interface']
    raw = wire.encode(obs)
    stage, _, rgb = wire.unpack(raw)
    return stage, wire.digest(raw), interface, prompt(obs['meta'],interface), rgb


def pack(raw, interface):
    return wire.encode(dict(observation=json.loads(raw), interface=interface))


def sources():
    return {p.name:wire.digest(p.read_bytes().replace(b'\r\n', b'\n')) for p in
            (Path(__file__), Path(wire.__file__), Path(control.__file__))}


def serve(checkpoint, channel):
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
        k,query,interface,text,views = unpack(payload)
        start = time.perf_counter_ns()
        content = [{'type':'image'}, {'type':'image'}, {'type':'text','text':text}]
        template = processor.apply_chat_template([{'role':'user','content':content}],
                                                  tokenize=False,add_generation_prompt=True)
        batch = processor(text=[template],images=[Image.fromarray(v) for v in views],return_tensors='pt')
        output = model.generate(**batch,max_new_tokens=LIMITS[k],do_sample=False,num_beams=1)
        n = batch.input_ids.shape[1]
        suffix = output[0,n:]
        answer = processor.decode(suffix,skip_special_tokens=True)
        elapsed = (time.perf_counter_ns()-start)/1e6
        wire.require(not {'mujoco','libero','robosuite','pose_controls'}.intersection(sys.modules))
        word,vector = control.decode(answer,interface) if k==2 else (wire.parse(k,answer),None)
        reply = dict(query=query, choice=word, tokens=len(suffix), ms=elapsed,
                     response=wire.digest(wire.encode([suffix.tolist(),answer])), vector=vector)
        # Retain only admitted, bounded control syntax. Never archive arbitrary generated text.
        syntax = answer.strip() if k==2 and word!='INVALID' else None
        return dict(reply=reply, syntax=syntax, prompt=wire.digest(text.encode()), input_tokens=n)

    def send(obj):
        channel.write(wire.encode(obj)+b'\n')
        channel.flush()

    for _ in range(2):
        decide(pack(wire.synthetic(0),'alias'))
    checks = {mode:[decide(pack(wire.synthetic(2),mode)) for _ in range(2)] for mode in control.FORMATS}
    send(dict(pin=revision,torch=torch.__version__,transformers=transformers.__version__,device='cpu',
              threads=8,dtype='bfloat16',decoder='greedy_sdpa',warmups=2,checks=checks,limits=list(LIMITS),
              prompts=wire.instructions_pin(),code=sources()))
    while line := sys.stdin.buffer.readline(530001):
        wire.require(line.endswith(b'\n') and len(line)<=530000)
        send(decide(line[:-1]))


if __name__=='__main__':
    channel = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        serve(sys.argv[1],channel)
