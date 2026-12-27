"""Isolated 2B worker. Reuse the exact 118 observation decoder, prompts and action grammar."""
from __future__ import annotations

from contextlib import redirect_stdout
import os
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
for folder in (HERE.parent/'codex-118-rua-release-or-retain',HERE.parent/'vla-diag-multimodel-and-pace'):
    sys.path.insert(0,str(folder))
import expansion_contract as contract
import infer118
from infer118 import synthetic, unpack, wire


def code():
    files = (Path(__file__),Path(contract.__file__),Path(contract.__file__).with_name('expansion_pins.json'))
    return {**infer118.code(),**{p.name:wire.digest(p.read_bytes().replace(b'\r\n',b'\n')) for p in files}}


def serve(checkpoint,channel):
    wire.require(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and os.environ.get('HF_HUB_OFFLINE')=='1')
    root = Path(checkpoint).resolve(strict=True)
    wire.require({p.name for p in root.iterdir()}==set(contract.PINS['qwen']['files']) and
                 not any(p.is_symlink() for p in root.iterdir()))
    revision = contract.verify_snapshot(root,'qwen')
    wire.require(revision==wire.PIN)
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
