"""Isolated, stateless boolean tool caller. Does not import the evaluator, scene library or simulator."""
import base64
from contextlib import redirect_stdout
from hashlib import sha256
from importlib.metadata import version
import json
import math
import os
from pathlib import Path
import sys
from time import perf_counter_ns as clock

HERE = Path(__file__).resolve().parent
ORIGIN = '78aeea5a9b26d49c5063b39a7e70c888b514564867e040eba519f67fcb454367'
SIZE = 256*256*3
VALUES = ('false','true')
PROBES = tuple('For this communication check reply only with the JSON boolean '+b+'.' for b in VALUES)


def need(ok,why):
    if not ok:
        raise ValueError(why)


def encode(x):
    return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


def sha(b):
    return sha256(b).hexdigest()


def pin(x):
    return sha(encode(x))


def unpack(packet):
    obj = json.loads(packet)
    need(encode(obj)==packet and set(obj)=={'text','rgb'},'unexpected metadata')
    rgb = base64.b64decode(obj['rgb'],validate=True)
    text = obj['text']
    need(len(rgb)==2*SIZE and type(text) is str and text.isascii() and 0<len(text)<1400 and
         (text in PROBES or (text.startswith('You control a robot. Image 1 is the current front view.') and
          text.count('\nUser: ')==1 and len(text.splitlines())==4 and
          text.splitlines()[-1] in ['Set the tool argument '+k+'. Reply only with the JSON boolean true or false.'
          for k in ('retry_first','second_to_basket')])),'unknown instruction or view')
    key = sha(b''.join(sha256(s).digest() for s in (text.encode(),rgb[:SIZE],rgb[SIZE:])))
    return key,text,rgb


def choose(scores):
    need(type(scores) is list and len(scores)==2 and all(type(s) is float and math.isfinite(s) for s in scores),
         'invalid scores')
    return 'INVALID' if scores[0]==scores[1] else VALUES[int(scores[1]>scores[0])]


def probe(b):
    return encode(dict(text=PROBES[b],rgb=base64.b64encode(bytes(2*SIZE)).decode('ascii')))


def profile(ids):
    need(len(ids)==len(set(ids))==2 and all(type(i) is int and i>0 for i in ids),'invalid token ids')
    return dict(schema='live-bool-peer-v1',base=ORIGIN,runner=sha(Path(__file__).read_bytes().replace(b'\r\n',b'\n')),
                tokens=list(zip(VALUES,ids)),warmups=2,repetitions=2,tie='INVALID')


def check(doc):
    need(set(doc)=={'question','prompt','packet','token_digest','input_tokens','logits','answer','local_ns'}
         and all(type(doc[k]) is int and doc[k]>0 for k in ('input_tokens','local_ns')) and
         all(len(doc[k])==64 and bytes.fromhex(doc[k]).hex()==doc[k]
             for k in ('question','prompt','packet','token_digest')) and doc['answer']==choose(doc['logits']),
         'malformed model receipt')


def gate(spec,checks):
    need(len(checks)==4 and pin(profile([i for _,i in spec['tokens']]))==pin(spec),'profile mismatch')
    for k,row in enumerate(checks):
        check(row)
        b = k%2
        packet = probe(b)
        key,text,_ = unpack(packet)
        need(row['answer']==VALUES[b] and row['question']==key and row['packet']==sha(packet) and
             row['prompt']==sha(text.encode()) and pin(dict(row,local_ns=0))==pin(dict(checks[b],local_ns=0)),
             'incorrect or nondeterministic communication probe')
    need(checks[0]['token_digest']!=checks[1]['token_digest'],'text ignored')
    return dict(profile=spec,checks=checks,anchor=pin([spec,[dict(d,local_ns=0) for d in checks]]))


def serve(checkpoint,folder,anchor,channel):
    sys.path.insert(0,str(HERE))
    import infer283 as old
    need(pin(old.profile())==ORIGIN and all(os.environ[k]=='1' for k in ('HF_HUB_OFFLINE','TRANSFORMERS_OFFLINE'))
         and len(os.environ['CUDA_VISIBLE_DEVICES'])==1 and os.environ['CUDA_VISIBLE_DEVICES'].isdigit()
         and {k:version(k) for k in old.STACK}==old.STACK,'wrong checkpoint or environment')
    folder.mkdir()
    old.verify(checkpoint)
    import torch
    from PIL import Image
    from transformers import Qwen3VLForConditionalGeneration as Model, AutoProcessor
    need(torch.__version__==old.profile()['torch_build'] and torch.cuda.device_count()==1 and
         torch.cuda.get_device_name(0)=='NVIDIA GeForce RTX 4090' and torch.cuda.is_bf16_supported(),'device drift')
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.manual_seed(0)
    torch.backends.cuda.matmul.allow_tf32 = False
    proc = AutoProcessor.from_pretrained(checkpoint,local_files_only=True,trust_remote_code=False)
    ids = []
    for value in VALUES:
        tok, = proc.tokenizer.encode(value,add_special_tokens=False)
        need(proc.tokenizer.decode([tok])==value,'not a direct boolean token')
        ids.append(tok)
    spec = profile(ids)
    net = Model.from_pretrained(checkpoint,local_files_only=True,trust_remote_code=False,use_safetensors=True,
                                dtype=torch.bfloat16,attn_implementation='sdpa').to('cuda:0').eval()
    need(net.dtype==torch.bfloat16 and all(p.device.type=='cuda' for p in net.parameters()),'model placement')

    @torch.inference_mode()
    def predict(packet):
        key,text,rgb = unpack(packet)
        torch.cuda.synchronize()
        start = clock()
        dialogs = [{'role':'user','content':[{'type':'image'},{'type':'image'},{'type':'text','text':text}]}]
        prompt = proc.apply_chat_template(dialogs,tokenize=False,add_generation_prompt=True)
        views = [Image.frombytes('RGB',(256,256),b) for b in (rgb[:SIZE],rgb[SIZE:])]
        tokens = proc(text=[prompt],images=views,return_tensors='pt')
        tokens_list = tokens.input_ids.tolist()[0]
        batch = tokens.to('cuda:0')
        out = net(**batch,use_cache=False,logits_to_keep=1)
        logits = out.logits[0,-1,ids].float().cpu().tolist()
        torch.cuda.synchronize()
        elapsed = clock()-start
        need(not {'mujoco','libero','robosuite','plan300','run300','physical300','audit300'} & set(sys.modules),
             'not isolated')
        return dict(question=key,prompt=sha(text.encode()),packet=sha(packet),token_digest=pin(tokens_list),
                    input_tokens=len(tokens_list),logits=logits,answer=choose(logits),local_ns=elapsed)

    for k in range(2):
        predict(probe(k))
    checks = [predict(probe(k%2)) for k in range(4)]
    with (folder/'checks.json').open('xb') as f:
        f.write(encode(dict(profile=spec,checks=checks))+b'\n')
    result = gate(spec,checks)
    with (folder/'gate.json').open('xb') as f:
        f.write(encode(result)+b'\n')
    if anchor=='check':
        channel.write(encode(result)+b'\n')
        channel.flush()
        return
    hello = encode(dict(gate=anchor))+b'\n'
    need(result['anchor']==anchor and sys.stdin.buffer.readline(1024)==hello,'unrecognized host')
    with (folder/'calls.jsonl').open('xb') as f:
        channel.write(hello)
        channel.flush()
        while packet := sys.stdin.buffer.readline(530001):
            need(packet.endswith(b'\n') and len(packet)<=530000 and unpack(packet[:-1])[1] not in PROBES,
                 'unexpected request')
            row = predict(packet[:-1])
            check(row)
            f.write(encode(row)+b'\n')
            f.flush()
            channel.write(encode(dict(question=row['question'],answer=row['answer']))+b'\n')
            channel.flush()


if __name__=='__main__':
    channel = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        serve(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3],channel)
