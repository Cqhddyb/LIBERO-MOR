"""Isolated visual router. One text and two user-facing RGB frames only."""
import base64
from contextlib import redirect_stdout
from hashlib import sha256
from importlib.metadata import version
import json
import math
import os
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
SIZE = 256*256*3
SNAPSHOT = '9106e0b6e0c9fe5a02ecc0fd0fc644b61649f77e672cdfe50426aef19b9c652d'
STACK = dict(torch='2.7.1',transformers='5.4.0',torchvision='0.22.1',Pillow='13.0.0',
             tokenizers='0.22.2',safetensors='0.8.0',numpy='2.2.6')
LETTERS = 'ABCD'
QUESTION = 'Choose a robot tool. For this communication check answer A, not B, C or D.'


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def dump(v):
    return json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


def sha(b):
    return sha256(b).hexdigest()


def pin(v):
    return sha(dump(v))


def weights():
    path = HERE/'snapshot.json'
    doc = json.loads(path.read_bytes())
    require(pin(doc)==SNAPSHOT,'checkpoint lock changed')
    return doc


def profile():
    return dict(schema='two-bin-tool-peer-v1',checkpoint=weights()['revision'],snapshot=SNAPSHOT,
                worker=sha(Path(__file__).read_bytes().replace(b'\r\n',b'\n')),stack=STACK,
                accelerator='RTX4090',torch_build='2.7.1+cu126',attention='sdpa',dtype='bfloat16',
                next_tokens=[32,33,34,35],ties='INVALID',warmups=2,checks=2,cache=False,batch=1)


def verify(path):
    require(path.resolve(strict=True)==path,'indirect checkpoint')
    files = weights()['files']
    require({f.name for f in path.iterdir()}==set(files),'unexpected checkpoint content')
    for name,(size,oid) in files.items():
        p = path/name
        require(p.is_file() and p.resolve()==p and p.stat().st_size==size,'bad checkpoint file')
        if len(oid)==64:
            h = sha256()
        else:
            from hashlib import sha1
            h = sha1(f'blob {size}\0'.encode())
        with p.open('rb') as f:
            for b in iter(lambda:f.read(8<<20),b''):
                h.update(b)
        require(h.hexdigest()==oid,'different checkpoint bytes')


def wire(text,rgb):
    return dump(dict(text=text,rgb=base64.b64encode(rgb).decode()))


def unpack(packet):
    d = json.loads(packet)
    require(dump(d)==packet and set(d)=={'text','rgb'},'unexpected metadata')
    text = d['text']
    rgb = base64.b64decode(d['rgb'],validate=True)
    require(len(rgb)==2*SIZE and type(text) is str and text.isascii() and 0<len(text)<1500 and
            (text==QUESTION or (text.startswith('Choose a robot tool.\n') and
             text.endswith('Reply only A, B, C or D.') and text.count('\nUser: ')==1)),'unknown input')
    key = sha(b''.join(sha256(b).digest() for b in (text.encode(),rgb[:SIZE],rgb[SIZE:])))
    return key,text,rgb


def choose(logits):
    require(type(logits) is list and len(logits)==4 and all(type(v) is float and math.isfinite(v)
            for v in logits),'invalid readout')
    high = max(logits)
    return LETTERS[logits.index(high)] if logits.count(high)==1 else 'INVALID'


def serve(checkpoint,folder,channel):
    spec = profile()
    require(all(os.getenv(k)=='1' for k in ('HF_HUB_OFFLINE','TRANSFORMERS_OFFLINE')) and
            len(os.environ['CUDA_VISIBLE_DEVICES'])==1 and os.environ['CUDA_VISIBLE_DEVICES'].isdigit() and
            {k:version(k) for k in STACK}==STACK,'unapproved inference configuration')
    verify(checkpoint)
    folder.mkdir()
    import torch
    from PIL import Image
    from transformers import Qwen3VLForConditionalGeneration as Model, AutoProcessor
    require(torch.__version__==spec['torch_build'] and torch.cuda.device_count()==1 and
            torch.cuda.get_device_name(0)=='NVIDIA GeForce RTX 4090' and torch.cuda.is_bf16_supported(),
            'different device or build')
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.manual_seed(0)
    torch.backends.cuda.matmul.allow_tf32 = False
    proc = AutoProcessor.from_pretrained(checkpoint,local_files_only=True,trust_remote_code=False)
    require([proc.tokenizer.encode(c,add_special_tokens=False) for c in LETTERS]==[[32],[33],[34],[35]],
            'different answer tokens')
    net = Model.from_pretrained(checkpoint,local_files_only=True,trust_remote_code=False,use_safetensors=True,
                                dtype=torch.bfloat16,attn_implementation='sdpa').to('cuda:0').eval()
    require(net.dtype==torch.bfloat16 and all(p.device.type=='cuda' for p in net.parameters()),'model placement')

    @torch.inference_mode()
    def predict(packet):
        key,text,rgb = unpack(packet)
        torch.cuda.synchronize()
        start = time.perf_counter_ns()
        dialogs = [{'role':'user','content':[{'type':'image'},{'type':'image'},{'type':'text','text':text}]}]
        prompt = proc.apply_chat_template(dialogs,tokenize=False,add_generation_prompt=True)
        views = [Image.frombytes('RGB',(256,256),b) for b in (rgb[:SIZE],rgb[SIZE:])]
        tokens = proc(text=[prompt],images=views,return_tensors='pt')
        ids = tokens.input_ids.tolist()[0]
        batch = tokens.to('cuda:0')
        out = net(**batch,use_cache=False,logits_to_keep=1)
        logits = out.logits[0,-1,32:36].float().cpu().tolist()
        torch.cuda.synchronize()
        elapsed = time.perf_counter_ns()-start
        require(not {'mujoco','libero','robosuite','audit282','vla_diag_rua_visual_tool','host283'} & set(sys.modules),
                'not an isolated worker')
        return dict(question=key,prompt=sha(text.encode()),packet=sha(packet),token_digest=pin(ids),
                    input_tokens=len(ids),logits=logits,letter=choose(logits),local_ns=elapsed)

    probe = wire(QUESTION,bytes(2*SIZE))
    for _ in range(2):
        predict(probe)
    checks = [predict(probe),predict(probe)]
    anchor = pin(dict(checks[0],local_ns=0))
    require(checks[0]['letter']=='A' and anchor==pin(dict(checks[1],local_ns=0)) and
            os.getenv('RUA_GATE_ANCHOR',anchor)==anchor,'unstable communication check')
    gate = dict(profile=spec,checks=checks,anchor=anchor)
    with (folder/'gate.json').open('xb') as f:
        f.write(dump(gate)+b'\n')
    seen = set()
    with (folder/'calls.jsonl').open('xb') as f:
        channel.write(dump(gate)+b'\n')
        channel.flush()
        while line := sys.stdin.buffer.readline(530001):
            require(line.endswith(b'\n') and len(line)<=530000,'incomplete input')
            packet = line[:-1]
            key,text,_ = unpack(packet)
            require(text!=QUESTION and key not in seen and 'RUA_GATE_ANCHOR' in os.environ,'duplicate or ungated')
            seen.add(key)
            answer = predict(packet)
            f.write(dump(answer)+b'\n')
            f.flush()
            channel.write(dump(answer)+b'\n')
            channel.flush()


if __name__=='__main__':
    channel = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        serve(Path(sys.argv[1]),Path(sys.argv[2]),channel)
