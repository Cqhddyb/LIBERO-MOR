"""Stateless named skill peer. Isolated from the simulator; receives only the named question and RGB."""
from contextlib import redirect_stdout
from importlib.metadata import version
import math
import os
from pathlib import Path
import sys
from time import perf_counter_ns as clock

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
if not (HERE/'vla_diag_rua_named_skills.py').exists():
    sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_named_skills as skill
from vla_diag_rua_named_skills import pin, sha, need, wire

BASE = '78aeea5a9b26d49c5063b39a7e70c888b514564867e040eba519f67fcb454367'
TOKENS = dict(wait=3783,retry=22683,tray=34688,basket=14024)
WORDS = tuple(TOKENS)
TESTS = tuple('Communication test. Complete "Skill:" with the word '+a+'.' for a in WORDS)


def profile():
    files = [Path(k.__file__) for k in (skill,wire)] + [Path(__file__)]
    return dict(base=BASE,schema=skill.SCHEMA,code={p.name:sha(p.read_bytes().replace(b'\r\n',b'\n')) for p in files},
                prefix=skill.PREFIX,tokens=TOKENS,options=skill.ACTIONS,tie='INVALID',probes=2,warmups=2)


def choose(j, values):
    need(type(j) is int and j in (0,1) and type(values) is list and len(values)==2 and
         all(type(x) is float and math.isfinite(x) for x in values),'invalid readout')
    return 'INVALID' if values[0]==values[1] else skill.ACTIONS[j][int(values[1]>values[0])]


def check(c):
    need(set(c)=={'question','prompt','packet','stage','token_digest','input_tokens','logits','action','local_ns'}
         and all(type(c[k]) is int and c[k]>0 for k in ('input_tokens','local_ns')) and
         all(len(c[k])==64 and bytes.fromhex(c[k]).hex()==c[k] for k in ('question','prompt','packet','token_digest'))
         and choose(c['stage'],c['logits'])==c['action'],'invalid call receipt')


def probe(i):
    return wire.payload(TESTS[i],bytes(2*skill.SIZE))


def gate(checks):
    need(len(checks)==8,'incomplete communication test')
    stable = []
    for i,c in enumerate(checks):
        check(c)
        k = i%4
        text,_,views = skill.unpack(probe(k))
        need(c['stage']==k//2 and c['question']==skill.key(text,views) and c['packet']==sha(probe(k)[:-1]) and
             c['prompt']==sha(text.encode()) and c['action']==WORDS[k],'different probe or skill')
        stable.append(dict(c,local_ns=0))
    need(stable[:4]==stable[4:] and len({c['token_digest'] for c in stable})==4,'unstable or ignored prompt')
    return dict(profile=profile(),checks=checks,anchor=pin([profile(),stable]))


def serve(checkpoint,folder,anchor,out):
    import infer283 as base
    need(pin(base.profile())==BASE and {k:version(k) for k in base.STACK}==base.STACK and
         all(os.environ[k]=='1' for k in ('HF_HUB_OFFLINE','TRANSFORMERS_OFFLINE')) and
         len(os.environ['CUDA_VISIBLE_DEVICES'])==1 and os.environ['CUDA_VISIBLE_DEVICES'].isdigit(),'wrong stack')
    folder.mkdir()
    base.verify(checkpoint)
    import torch
    from PIL import Image
    from transformers import AutoProcessor, Qwen3VLForConditionalGeneration as Model
    need(torch.__version__==base.profile()['torch_build'] and torch.cuda.device_count()==1 and
         torch.cuda.get_device_name(0)=='NVIDIA GeForce RTX 4090' and torch.cuda.is_bf16_supported(), 'wrong device')
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.manual_seed(0)
    torch.backends.cuda.matmul.allow_tf32 = False
    proc = AutoProcessor.from_pretrained(checkpoint,local_files_only=True,trust_remote_code=False)
    def ids(text):
        return proc.tokenizer.encode(text,add_special_tokens=False)
    for name,t in TOKENS.items():
        word = ' '+name
        need(ids(word)==[t] and proc.tokenizer.decode([t])==word and ids(skill.PREFIX+word)==ids(skill.PREFIX)+[t],
             'skill is not one lossless token')
    net = Model.from_pretrained(checkpoint,local_files_only=True,trust_remote_code=False,use_safetensors=True,
                                dtype=torch.bfloat16,attn_implementation='sdpa').to('cuda:0').eval()
    need(net.dtype==torch.bfloat16 and all(p.device.type=='cuda' for p in net.parameters()),'model placement')

    @torch.inference_mode()
    def predict(packet,probe_id=None):
        text,rgb,views = skill.unpack(packet)
        if probe_id is None:
            j = skill.stage(text)
            need(views[0]!=views[1],'duplicate views')
        else:
            need(packet==probe(probe_id),'unexpected probe')
            j = probe_id//2
        options = skill.ACTIONS[j]
        torch.cuda.synchronize()
        start = clock()
        dialog = [{'role':'user','content':[{'type':'image'},{'type':'image'},{'type':'text','text':text}]}]
        query = proc.apply_chat_template(dialog,tokenize=False,add_generation_prompt=True)+skill.PREFIX
        images = [Image.frombytes('RGB',(256,256),x) for x in (rgb[:skill.SIZE],rgb[skill.SIZE:])]
        tokens = proc(text=[query],images=images,return_tensors='pt')
        sequence = tokens.input_ids.tolist()[0]
        pred = net(**tokens.to('cuda:0'),use_cache=False,logits_to_keep=1)
        logits = pred.logits[0,-1,[TOKENS[a] for a in options]].float().cpu().tolist()
        torch.cuda.synchronize()
        elapsed = clock()-start
        need(not {'mujoco','libero','robosuite','plan300','host305','host309','audit300'}&set(sys.modules),
             'worker must be isolated')
        return dict(question=skill.key(text,views),prompt=sha(text.encode()),packet=sha(packet[:-1]),stage=j,
                    token_digest=pin(sequence),input_tokens=len(sequence),logits=logits,action=choose(j,logits),
                    local_ns=elapsed)

    for k in (0,2):
        predict(probe(k),k)
    checks = [predict(probe(k%4),k%4) for k in range(8)]
    wire.save(folder/'checks.json',checks)
    result = gate(checks)
    wire.save(folder/'gate.json',result)
    if anchor=='check':
        print(result['anchor'],file=sys.stderr,flush=True)
        return
    hello = wire.encode(dict(gate=anchor))+b'\n'
    need(result['anchor']==anchor and sys.stdin.buffer.readline(1024)==hello,'gate drift')
    with (folder/'calls.jsonl').open('xb') as log:
        out.write(hello)
        out.flush()
        while line := sys.stdin.buffer.readline(530001):
            call = predict(line)
            check(call)
            log.write(wire.encode(call)+b'\n')
            log.flush()
            out.write(wire.encode(dict(question=call['question'],answer=call['action']))+b'\n')
            out.flush()


if __name__=='__main__':
    channel = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        serve(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3],channel)
