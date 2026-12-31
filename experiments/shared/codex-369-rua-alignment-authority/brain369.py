"""Isolated one-view upper controller. Offline CPU, exact 8B snapshot, no simulator import."""
from contextlib import redirect_stdout
from hashlib import sha1,sha256
from importlib.metadata import version
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns as now

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import policy369 as p
from policy369 import enc,need,sha

MODEL = '611e97f3f5c029ccc5f7d99bc6a74f27abfaf90c8875956e186d53defbd0d44e'
STACK = dict(torch='2.7.1',transformers='5.4.0',torchvision='0.22.1',Pillow='13.0.0',
             tokenizers='0.22.2',safetensors='0.8.0',numpy='2.2.6')
IDS = [32,33,34,35]


def verify(root):
    m = json.loads((HERE/'snapshot.json').read_bytes())
    need(sha(enc(m))==MODEL and root.resolve(strict=True)==root and
         {f.name for f in root.iterdir()}==set(m['files']),'different snapshot')
    for name,(size,digest) in m['files'].items():
        f = root/name
        need(f.resolve()==f and f.is_file() and f.stat().st_size==size,'different medium')
        h = sha256() if len(digest)==64 else sha1(f'blob {size}\0'.encode())
        with f.open('rb') as src:
            while chunk := src.read(8<<20):
                h.update(chunk)
        need(h.hexdigest()==digest,'changed checkpoint bytes')


def serve(root,anchor,channel):
    need(sys.flags.isolated and sys.flags.no_site and sys.version.split()[0]=='3.12.16' and
         {k:version(k) for k in STACK}==STACK and os.getenv('CUDA_VISIBLE_DEVICES')=='' and
         all(os.getenv(k)=='1' for k in ('HF_HUB_OFFLINE','TRANSFORMERS_OFFLINE')),'profile drift')
    verify(root)
    import torch
    from PIL import Image
    from transformers import AutoProcessor,Qwen3VLForConditionalGeneration
    need(torch.__version__=='2.7.1+cu126' and torch.cuda.device_count()==0,'unexpected device')
    torch.set_num_threads(8)
    torch.set_num_interop_threads(1)
    torch.manual_seed(0)
    args = dict(local_files_only=True,trust_remote_code=False)
    proc = AutoProcessor.from_pretrained(root,**args)
    need([proc.tokenizer.encode(s,add_special_tokens=False) for s in 'ABCD']==[[k] for k in IDS],'token drift')
    net = Qwen3VLForConditionalGeneration.from_pretrained(root,**args,use_safetensors=True,dtype=torch.bfloat16,
                                                         attn_implementation='sdpa').eval()
    need(net.dtype==torch.bfloat16 and all(v.device.type=='cpu' for v in net.parameters()),'device drift')

    def emit(row):
        channel.write(enc(row)+b'\n')
        channel.flush()

    @torch.inference_mode()
    def predict(text,rgb):
        dialog = [{'role':'user','content':[{'type':'image'},{'type':'text','text':text}]}]
        prompt = proc.apply_chat_template(dialog,tokenize=False,add_generation_prompt=True)
        images = [Image.frombytes('RGB',(256,256),rgb)]
        inputs = proc(text=[prompt],images=images,return_tensors='pt')
        tokens = inputs.input_ids.tolist()[0]
        scores = net(**inputs,use_cache=False,logits_to_keep=1).logits[0,-1,IDS].float().tolist()
        need(not torch.cuda.is_initialized() and not {'libero','robosuite','mujoco'}&set(sys.modules),'isolation drift')
        return dict(prompt=sha(text.encode()),tokens=sha(enc(tokens)),length=len(tokens),logits=scores)

    checks = []
    for s in 'ADAD':
        row = predict('For this communication check, reply with the single letter '+s+'.',bytes(p.SIZE))
        need('ABCD'[p.choice(row['logits'])[0]]==s,'incorrect synthetic response')
        checks.append(row)
    need(checks[:2]==checks[2:],'unstable synthetic response')
    profile = dict(checks=checks,stack=STACK,snapshot=MODEL,cue=sha(p.CUE.encode()),tokens=IDS,
                   code=[sha((HERE/n).read_bytes()) for n in ('brain369.py','policy369.py')])
    if anchor=='check':
        emit(profile)
        return
    need(sha(enc(profile))==anchor,'enrollment mismatch')
    bank = sys.stdin.buffer.read(16*p.SPAN)
    need(len(bank)==16*p.SPAN,'missing motor bank')
    emit(dict(motor=sha(bank),anchor=anchor))
    while line := sys.stdin.buffer.readline(513):
        data = line+sys.stdin.buffer.read(p.SIZE)
        _,text,rgb = p.parse(data)
        start = now()
        out = predict(p.CUE.format(text),rgb)
        emit(p.reply(data,bank=bank,ns=now()-start,**out))


if __name__=='__main__':
    channel = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        serve(Path(sys.argv[1]),sys.argv[2],channel)
