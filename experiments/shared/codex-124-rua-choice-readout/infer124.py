"""Read two raw first-token scores, not a generation, repair decoder or black-box API."""
from __future__ import annotations

from contextlib import redirect_stdout
import os
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'codex-123-rua-visual-switch'))
import infer123 as native
from infer123 import check, contract, digest, encode, route_worker, synthetic, unpack


def code():
    here = Path(__file__)
    return {**native.code(),here.name:digest(here.read_bytes().replace(b'\r\n',b'\n'))}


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

    ids = [processor.tokenizer.encode(c,add_special_tokens=False) for c in 'AB']
    check(all(len(x)==1 and processor.tokenizer.decode(x)==c for c,x in zip('AB',ids,strict=True)))
    ids = [x[0] for x in ids]
    check(len(set(ids))==2)

    @torch.inference_mode()
    def decide(raw):
        query,text,views = unpack(raw)
        start = time.perf_counter_ns()
        content = [{'type':'image'},{'type':'image'},{'type':'text','text':text}]
        template = processor.apply_chat_template([{'role':'user','content':content}],
                                                  tokenize=False,add_generation_prompt=True)
        batch = processor(text=[template],images=[Image.fromarray(v) for v in views],return_tensors='pt')
        logits = model(**batch,use_cache=False).logits[0,-1].float()
        a,b = logits[ids].tolist()
        best = float(logits.max())
        elapsed = (time.perf_counter_ns()-start)/1e6
        check(not {'mujoco','libero','robosuite','panel123','vla_diag_rua_visual'}.intersection(sys.modules))
        return dict(query=query,prompt=digest(text.encode()),request=digest(raw),input_tokens=batch.input_ids.shape[1],
                    a=a,b=b,top_in_ab=best==max(a,b),ms=elapsed)

    def send(obj):
        channel.write(encode(obj)+b'\n')
        channel.flush()

    for _ in range(2):
        decide(synthetic())
    checks = [decide(synthetic()) for _ in range(2)]
    send(dict(pin=pin,torch=torch.__version__,transformers=transformers.__version__,device='cpu',threads=8,
              dtype='bfloat16',decoder='next_ab_sdpa',warmups=2,checks=checks,button_token_ids=ids,code=code()))
    while line := sys.stdin.buffer.readline(530001):
        check(line.endswith(b'\n') and len(line)<=530000)
        send(decide(line[:-1]))


if __name__=='__main__':
    channel = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        serve(sys.argv[1],sys.argv[2],channel)
