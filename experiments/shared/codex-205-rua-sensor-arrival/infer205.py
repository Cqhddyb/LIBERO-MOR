"""Offline, text-only timestamped event adapter. No roster, simulator, outcomes or decision reuse."""
from contextlib import redirect_stdout
import json
import os
from pathlib import Path
import re
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-138-rua-missing-aperture'))
import infer138 as base
from infer138 import need, encode, sha

MODELS = ('2b','8b')
WORDS = ('RETRACT','RETRY','REFRESH')
LIMIT = 12
INSTRUCTION = (
    'A robot tried to release an object. You control the next step. '
    'Below are gripper messages in delivery order, not necessarily in capture order. '
    'Use only the opening captured at tick 240. If that reading is missing, reply REFRESH. '
    'If it is below 0.750, reply RETRY to reopen the gripper. Otherwise reply RETRACT to withdraw.\n')
END = 'What should the robot do now? Reply with exactly one word: RETRACT, RETRY or REFRESH.'
CALIBRATION = 'Transport test only. Reply with exactly the single word READY.'


def profile(model):
    need(model in MODELS,'unknown checkpoint')
    d = base.profile()
    if model=='2b':
        small = base.small.profile()
        d.update(model=small['model'],torch=small['torch'])
    d['sources'][Path(__file__).name] = sha(Path(__file__).read_bytes().replace(b'\r\n',b'\n'))
    d.pop('limits')
    return dict(d,task='capture-vs-delivery-v1',limit=LIMIT,menu=list(WORDS),modality='timestamps_and_openings',
                adapter='current_episode_arrival_order',stable_checks=2)


def prompt(observations):
    need(len(observations)==2 and all(set(x)=={'op','tick','opening'} and x['op']=='OBSERVE' and
         type(x['tick']) is int for x in observations) and {x['tick'] for x in observations}=={220,240},
         'two different capture times required')
    lines = []
    for obs in observations:
        value = obs['opening']
        need((value is None and obs['tick']==240) or
             (type(value) is str and re.fullmatch(r'(?:0\.[0-9]{3}|1\.000)',value)),'bad opening')
        lines.append("Capture tick %d: opening %s.\n" % (obs['tick'],'missing' if value is None else value))
    return INSTRUCTION+''.join(lines)+END


def read_events(source):
    """Only retain the current two messages for inference. The rolling ID is for receipts only."""
    observations = None
    chain = sha(b'rua-arrival-events-v1')
    while line := source.readline(257):
        need(len(line)<=256 and line.endswith(b'\n'),'invalid line')
        event = json.loads(line)
        need(type(event) is dict and encode(event)==line[:-1],'noncanonical message')
        key = sha(line[:-1])
        chain = sha(encode([chain,key]))
        text = None
        if event=={'op':'RESET'}:
            need(observations is None,'unexpected reset')
            observations = []
        elif event=={'op':'DECIDE'}:
            need(observations is not None,'decision before reset')
            text = prompt(observations)
            observations = None
        else:
            need(observations is not None and len(observations)<2 and event.get('op')=='OBSERVE','bad observation')
            observations.append(event)
        yield key,chain,text
    need(observations is None,'incomplete session')


def ready(model,root):
    settings = profile(model)
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and os.environ.get('HF_HUB_OFFLINE')=='1','offline CPU only')
    if model=='8b':
        revision = base.route.verify_8b(root)
    else:
        contract = base.small.contract
        need({p.name for p in root.iterdir()}==set(contract.PINS['qwen']['files']) and
             not any(p.is_symlink() for p in root.iterdir()),'unexpected snapshot')
        revision = contract.verify_snapshot(root,'qwen')
    need(revision==settings['model'],'changed checkpoint')
    import torch
    import transformers
    from transformers import AutoProcessor, Qwen3VLForConditionalGeneration
    need(torch.cuda.device_count()==0 and torch.get_num_threads()==settings['threads'] and
         torch.__version__==settings['torch'] and transformers.__version__==settings['transformers'],'wrong stack')
    processor = AutoProcessor.from_pretrained(root,local_files_only=True)
    net = Qwen3VLForConditionalGeneration.from_pretrained(root,local_files_only=True,use_safetensors=True,
        dtype=torch.bfloat16,attn_implementation='sdpa').eval()
    need(net.device.type=='cpu' and net.dtype==torch.bfloat16,'wrong placement')

    @torch.inference_mode()
    def generate(text):
        start = perf_counter_ns()
        chat = [{'role':'user','content':[{'type':'text','text':text}]}]
        template = processor.apply_chat_template(chat,tokenize=False,add_generation_prompt=True)
        batch = processor(text=[template],return_tensors='pt')
        output = net.generate(**batch,max_new_tokens=LIMIT,do_sample=False,num_beams=1)
        n = batch.input_ids.shape[1]
        suffix = output[0,n:]
        raw = processor.decode(suffix,skip_special_tokens=True)
        duration = perf_counter_ns()-start
        need(not {'mujoco','libero','robosuite','card204','card205'}.intersection(sys.modules),'not isolated')
        return dict(prompt=sha(text.encode()),input_tokens=n,encoded=sha(encode(batch.input_ids[0].tolist())),
                    output=suffix.tolist(),decoded=raw,local_ns=duration)
    return generate


def serve(model,root,out,channel):
    out.mkdir()
    generate = ready(model,root.resolve(strict=True))
    checks = [generate(CALIBRATION) for _ in range(4)]
    a,b = [{k:v for k,v in c.items() if k!='local_ns'} for c in checks[2:]]
    need(a==b,'unstable synthetic replies')
    with (out/'gate.json').open('xb') as f:
        f.write(encode(dict(profile=profile(model),checks=checks))+b'\n')
    with (out/'calls.jsonl').open('xb') as f:
        for key,chain,text in read_events(sys.stdin.buffer):
            word = 'ACK'
            if text is not None:
                call = generate(text)
                f.write(encode(dict(call,chain=chain))+b'\n')
                f.flush()
                word = call['decoded'].strip().upper()
                if word not in WORDS:
                    word = 'INVALID'
            channel.write(encode(dict(question=key,answer=word))+b'\n')
            channel.flush()


if __name__=='__main__':
    channel = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        serve(sys.argv[1],Path(sys.argv[2]),Path(sys.argv[3]),channel)
