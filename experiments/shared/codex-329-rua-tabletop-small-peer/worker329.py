"""Stateless two-view CPU participant. Assemble the four-file bundle with audit329.py."""
from contextlib import redirect_stdout
from hashlib import sha256
from importlib.metadata import version
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
NAMES = ('worker329.py','codec320.py','infer283.py','snapshot.json')
SNAPSHOT = '9106e0b6e0c9fe5a02ecc0fd0fc644b61649f77e672cdfe50426aef19b9c652d'
REVISION = '89644892e4d85e24eaac8bacfd4f463576704203'
STACK = dict(torch='2.7.1',transformers='5.4.0',torchvision='0.22.1',Pillow='13.0.0',
             tokenizers='0.22.2',safetensors='0.8.0',numpy='2.2.6')


def need(ok,why):
    if not ok:
        raise ValueError(why)


def profile(files):
    need(set(files)==set(NAMES),'wrong deployment')
    return dict(schema='tabletop-composed-2b-cpu-v1',revision=REVISION,snapshot=SNAPSHOT,
                sources={k:sha256(raw).hexdigest() for k,raw in files.items()},stack=STACK,
                build='2.7.1+cu126',device='cpu',threads=8,interop=1,dtype='bfloat16',attention='sdpa',
                batch=1,cache=False,seed=0,tokens=[['false',3849],['true',1866]],tie='INVALID',
                warmups=2,repetitions=2)


def qualify(codec,spec,checks):
    need(type(checks) is list and len(checks)==4,'need four alternating probes')
    anchors = []
    for i,c in enumerate(checks):
        codec.check(c)
        packet = codec.probe(i%2)
        text = codec.PROBES[i%2]
        need(c['question']==codec.unpack(packet)[0] and c['packet']==codec.sha(packet) and
             c['prompt']==codec.sha(text.encode()) and c['answer']==codec.VALUES[i%2],
             'incorrect communication probe')
        anchors.append(dict(c,local_ns=0))
    need(anchors[:2]==anchors[2:] and anchors[0]['token_digest']!=anchors[1]['token_digest'],
         'nondeterministic readout or ignored instruction')
    return dict(profile=spec,checks=checks,anchor=codec.pin([spec,anchors]))


def serve(weights,folder,anchor,channel):
    sys.path.insert(0,str(HERE))
    import codec320 as codec
    import infer283 as original
    spec = profile({k:(HERE/k).read_bytes() for k in NAMES})
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and
         all(os.getenv(k)=='1' for k in ('HF_HUB_OFFLINE','TRANSFORMERS_OFFLINE')) and
         {k:version(k) for k in STACK}==STACK and original.SNAPSHOT==SNAPSHOT and
         original.weights()['revision']==REVISION and sys.version.split()[0]=='3.12.16','environment drift')
    folder.mkdir(mode=0o700)
    original.verify(weights)
    import torch
    from PIL import Image
    from transformers import AutoProcessor, Qwen3VLForConditionalGeneration
    need(torch.__version__==spec['build'] and torch.cuda.device_count()==0,'CPU-only participant')
    torch.set_num_threads(spec['threads'])
    torch.set_num_interop_threads(spec['interop'])
    torch.manual_seed(spec['seed'])
    proc = AutoProcessor.from_pretrained(weights,local_files_only=True,trust_remote_code=False)
    for word,idx in spec['tokens']:
        need(proc.tokenizer.encode(word,add_special_tokens=False)==[idx] and
             proc.tokenizer.decode([idx])==word,'different boolean encoding')
    ids = [idx for _,idx in spec['tokens']]
    net = Qwen3VLForConditionalGeneration.from_pretrained(weights,local_files_only=True,trust_remote_code=False,
              use_safetensors=True,dtype=torch.bfloat16,attn_implementation=spec['attention']).eval()
    need(net.dtype==torch.bfloat16 and all(p.device.type=='cpu' for p in net.parameters()) and
         torch.get_num_threads()==8 and torch.get_num_interop_threads()==1,'placement or thread drift')

    @torch.inference_mode()
    def predict(packet):
        key,text,rgb = codec.unpack(packet)
        start = perf_counter_ns()
        dialogs = [{'role':'user','content':[{'type':'image'},{'type':'image'},{'type':'text','text':text}]}]
        prompt = proc.apply_chat_template(dialogs,tokenize=False,add_generation_prompt=True)
        views = [Image.frombytes('RGB',(256,256),b) for b in (rgb[:codec.SIZE],rgb[codec.SIZE:])]
        inputs = proc(text=[prompt],images=views,return_tensors='pt')
        tokens = inputs.input_ids.tolist()[0]
        out = net(**inputs,use_cache=False,logits_to_keep=1)
        logits = out.logits[0,-1,ids].float().tolist()
        elapsed = perf_counter_ns()-start
        need(not torch.cuda.is_initialized() and not {'libero','mujoco','robosuite','host322','read319',
             'audit329','vla_diag_rua_tabletop_audit'} & set(sys.modules),'participant not isolated')
        return dict(question=key,prompt=codec.sha(text.encode()),packet=codec.sha(packet),
                    input_tokens=len(tokens),token_digest=codec.pin(tokens),logits=logits,
                    answer=codec.choose(logits),local_ns=elapsed)

    for k in range(2):
        predict(codec.probe(k))
    checks = [predict(codec.probe(k%2)) for k in range(4)]
    with (folder/'checks.json').open('xb') as f:
        f.write(codec.encode(dict(profile=spec,checks=checks))+b'\n')
    result = qualify(codec,spec,checks)
    with (folder/'gate.json').open('xb') as f:
        f.write(codec.encode(result)+b'\n')
    if anchor=='check':
        channel.write(codec.encode(result)+b'\n')
        channel.flush()
        return
    need(result['anchor']==anchor,'different gate from enrollment')
    with (folder/'calls.jsonl').open('xb') as f:
        while line := sys.stdin.buffer.readline(530001):
            need(line.endswith(b'\n') and len(line)<=530000 and codec.unpack(line[:-1])[1] not in codec.PROBES,
                 'unrecognized request')
            row = predict(line[:-1])
            codec.check(row)
            f.write(codec.encode(row)+b'\n')
            f.flush()
            channel.write(codec.encode(dict(question=row['question'],answer=row['answer']))+b'\n')
            channel.flush()


if __name__=='__main__':
    channel = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        serve(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3],channel)
