"""Offline Qwen3-VL-8B peer for a checked note + the original public Atlas packet."""
from __future__ import annotations

from contextlib import redirect_stdout
import json
import os
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
for sibling in ('codex-030-benchmark-execution','codex-031-atlas'):
    sys.path.insert(0, str(HERE.parent/sibling))
import agent_protocol as wire
from route_worker import verify_8b


def prompt(meta,note):
    wire.require(set(note)=={'text','digest'} and len(note['text'])<1200 and
                 note['digest']==wire.digest(note['text'].encode()), 'invalid note')
    wire.require(meta['stage'] in (2,3), 'experience is available only after placement')
    return note['text']+'\nCurrent trial (images and measurements below refer only to this trial):\n'+wire.text(meta)


def request(query,note_hash):
    return wire.digest(wire.encode([query,note_hash]))


def packet(raw,note):
    doc = json.loads(raw)
    return wire.encode(dict(observation=doc,note=note))


def unpack(payload):
    doc = json.loads(payload)
    wire.require(set(doc)=={'observation','note'} and wire.encode(doc)==payload, 'unexpected data')
    raw = wire.encode(doc['observation'])
    k, _, rgb = wire.unpack(raw)
    return k,wire.digest(raw),prompt(doc['observation']['meta'],doc['note']),rgb,doc['note']['digest']


def synthetic():
    text = 'Synthetic practice: result ?'
    return packet(wire.synthetic(2),dict(text=text,digest=wire.digest(text.encode())))


def serve(checkpoint, channel):
    wire.require(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and os.environ.get('HF_HUB_OFFLINE')=='1')
    revision = verify_8b(checkpoint)
    import torch
    import transformers
    from PIL import Image
    from transformers import AutoProcessor, Qwen3VLForConditionalGeneration
    wire.require(torch.cuda.device_count()==0 and torch.get_num_threads()==8)
    processor = AutoProcessor.from_pretrained(checkpoint, local_files_only=True)
    model = Qwen3VLForConditionalGeneration.from_pretrained(
        checkpoint, local_files_only=True, use_safetensors=True, dtype=torch.bfloat16,
        attn_implementation='sdpa').eval()
    wire.require(model.device.type == 'cpu' and model.dtype==torch.bfloat16)

    @torch.inference_mode()
    def decide(payload):
        k,query,text,views,note = unpack(payload)
        start = time.perf_counter_ns()
        content = [{'type':'image'}, {'type':'image'}, {'type':'text','text':text}]
        template = processor.apply_chat_template([{'role':'user','content':content}],
                                                  tokenize=False,add_generation_prompt=True)
        batch = processor(text=[template],images=[Image.fromarray(v) for v in views],return_tensors='pt')
        output = model.generate(**batch,max_new_tokens=12,do_sample=False,num_beams=1)
        n = batch.input_ids.shape[1]
        suffix = output[0,n:]
        answer = processor.decode(suffix,skip_special_tokens=True)
        elapsed = (time.perf_counter_ns()-start)/1e6
        wire.require(not {'mujoco','libero','robosuite','pose_controls'}.intersection(sys.modules))
        reply = dict(query=query,choice=wire.parse(k,answer),tokens=len(suffix),
                     response=wire.digest(wire.encode([suffix.tolist(),answer])),ms=elapsed)
        wire.check(k,reply)
        return dict(reply=reply,request=request(query,note),note=note,
                    prompt=wire.digest(text.encode()),input_tokens=n)

    def send(obj):
        channel.write(wire.encode(obj)+b'\n')
        channel.flush()

    for _ in range(2):
        decide(synthetic())
    checks = [decide(synthetic()) for _ in range(2)]
    send(dict(pin=revision, torch=torch.__version__, transformers=transformers.__version__,
              device='cpu',threads=torch.get_num_threads(),dtype='bfloat16',decoder='greedy_sdpa',
              warmups=2,checks=checks,max_new_tokens=12,prompts=wire.instructions_pin(),
              code=wire.digest(Path(__file__).read_bytes().replace(b'\r\n',b'\n'))))
    while line := sys.stdin.buffer.readline(530001):
        wire.require(line.endswith(b'\n') and len(line)<=530000)
        send(decide(line[:-1]))


if __name__=='__main__':
    channel = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        serve(sys.argv[1],channel)
