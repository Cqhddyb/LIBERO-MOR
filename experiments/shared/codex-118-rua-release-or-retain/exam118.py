"""Freeze and run single-step decisions on verified, opposing physical opportunities."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import re
import subprocess

import freeze118 as f
from freeze118 import ACTIONS, HERE, PROTOCOL, encode, live, need, sha, write
import infer118 as model
from peer116 import PIN, PLAN
from vla_diag_rua_intent import INTENTS

MOTIONS = '10edd7e50b1ad0c23c66292e2fdc3c6cdb5922788f7427fa3db248b4ab0af6e7'
REPLAY = '283da91486b3c3ca08afb448117919a8b0f7de40963eca49507c59415fccd231'


def prepare(replay):
    states,pin = f.checked()
    need(pin==MOTIONS,'source drift')
    records = [{a:json.loads((replay/(j['key']+'.json')).read_bytes()) for a,j in c['jobs'].items()} for c in states]
    need(sha(encode(records))==REPLAY and sha(encode(records[:1]))==
         '767cf92c39154c460e08ef068e7c1387f8d7eb2f841872b8cf9c352f3d48c073','replay drift')
    f.audit(states,records)
    write(HERE/'windows.json',records)


def packet(job,folder):
    raw = (folder/(job['query']+'.bin')).read_bytes()
    payload = model.pack(raw,job['intent'],job['first'])
    query,text,rgb = model.unpack(payload)
    need(query==sha(raw)==job['query'] and live.rgb_pins(rgb)==job['rgb'] and sha(text.encode())==job['prompt']
         and sha(payload)==job['request'], 'unbound observation')
    return payload


def build(inputs=None):
    states,pin = f.checked()
    raw = (HERE/'windows.json').read_bytes().replace(b'\r\n',b'\n')
    need(pin==MOTIONS and sha(raw.rstrip())==REPLAY,'different physical audit')
    tables = f.audit(states,json.loads(raw))
    jobs = []
    for i,(state,evidence) in enumerate(zip(states,tables,strict=True)):
        if not evidence['discriminates']:
            continue
        case, = [c for c in PLAN if c.key==state['parent']]
        meta = case.meta([live.wire.OPTIONS[0][case.item],live.wire.OPTIONS[1]['pr'.index(case.goal[1])]],
                         state['opening'])
        for j,first in enumerate(ACTIONS[::(-1 if i%2 else 1)]):
            for intent in INTENTS[::(-1 if (i+j)%2 else 1)]:
                prompt = model.prompt(meta,intent,first)
                job = dict(index=i,query=state['query'],rgb=state['rgb'],first=first,intent=intent,
                           prompt=sha(prompt.encode()))
                if inputs is not None:
                    obs = (inputs/(state['query']+'.bin')).read_bytes()
                    need(json.loads(obs)['meta']==meta,'different history')
                    job['request'] = sha(model.pack(obs,intent,first))
                    packet(job,inputs)
                jobs.append(job)
    return dict(protocol=PROTOCOL,policy=PIN,code=model.code(),motions=MOTIONS,replay=REPLAY,tables=tables,jobs=jobs)


def checked():
    raw = (HERE/'inputs.json').read_bytes().replace(b'\r\n',b'\n')
    doc = json.loads(raw)
    expected = build()
    for job,original in zip(expected['jobs'],doc['jobs'],strict=True):
        need(re.fullmatch('[0-9a-f]{64}',original['request']),'missing packet commitment')
        job['request'] = original['request']
    need(encode(expected)+b'\n'==raw and len({j['request'] for j in doc['jobs']})==len(doc['jobs']),'schedule drift')
    return doc,sha(raw)


def verify(job,r):
    need(set(r)=={'query','request','response','prompt','button','tokens','input_tokens','ms'} and
         all(r[x]==job[x] for x in ('query','prompt','request')) and re.fullmatch('[0-9a-f]{64}',r['response']) and
         type(r['input_tokens']) is int and r['input_tokens']>0 and type(r['tokens']) is int and 0<r['tokens']<=12
         and type(r['ms']) is float and math.isfinite(r['ms']) and r['ms']>0 and r['button'] in ('A','B','INVALID'),
         'wrong decision binding, button or cost')


def gate(info):
    checks = info['checks']
    need(len(checks)==2 and info==dict(pin=PIN,torch='2.11.0+cu128',transformers='4.57.6',device='cpu',threads=8,
         dtype='bfloat16',decoder='greedy_sdpa',warmups=2,checks=checks,max_new_tokens=12,code=model.code()),
         'wrong inference profile')
    raw = model.synthetic()
    q,text,_ = model.unpack(raw)
    for r in checks:
        verify(dict(query=q,prompt=sha(text.encode()),request=sha(raw)),r)
    need(all(checks[0][k]==checks[1][k] for k in checks[0] if k!='ms'),'unstable synthetic decisions')


def run(folder,out,command,stop):
    spec,pin = checked()
    run_panel(spec, pin, gate, folder, out, command, stop)


def run_panel(spec, pin, gate, folder, out, command, stop, *, packet_fn=packet, verify_fn=verify):
    """Share transport and idempotency, never share a model-specific acceptance gate."""
    jobs = spec['jobs']
    need(stop in (4,len(jobs)) and len(jobs)>=4 and type(command) is list and command,'invalid panel')
    out.mkdir(exist_ok=True,parents=True)
    need(not list(out.glob('*.pending')), 'unresolved request')
    completed = sorted(out.glob('*.json'))
    for i,p in enumerate(completed):
        item = json.loads(p.read_bytes())
        info = json.loads((out/(item['gate']+'.gate')).read_bytes())
        gate(info)
        need(p.name==f'{i:02d}.json' and sha(encode(info))==item['gate'] and item['spec']==pin,'unbound record')
        verify_fn(jobs[i],item['reply'])
    if len(completed)>=stop:
        return
    need(stop==4 or len(completed)>=4,'pilot required first')
    packets = [packet_fn(j,folder) for j in jobs]
    with ThreadPoolExecutor(max_workers=1) as pool, subprocess.Popen(
            command,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        def read():
            line = pool.submit(proc.stdout.readline,16385).result(timeout=300)
            need(line.endswith(b'\n') and len(line)<=16384,'missing decision')
            obj = json.loads(line)
            need(line==encode(obj)+b'\n','malformed response')
            return obj
        try:
            info = read()
            gate(info)
            key = sha(encode(info))
            write(out/(key+'.gate'),info)
            for i in range(len(completed),stop):
                pending = out/f'{i:02d}.pending'
                write(pending,dict(spec=pin,gate=key,request=jobs[i]['request']))
                proc.stdin.write(packets[i]+b'\n')
                proc.stdin.flush()
                reply = read()
                verify_fn(jobs[i],reply)
                write(out/f'{i:02d}.json',dict(spec=pin,gate=key,reply=reply))
                pending.unlink()
                print('verified',i+1,flush=True)
            proc.stdin.close()
            need(proc.wait(timeout=45)==0,'unclean inference exit')
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('inputs',type=Path)
    ap.add_argument('--prepare',type=Path)
    ap.add_argument('--model',help='trusted argv as JSON')
    ap.add_argument('--out',type=Path)
    ap.add_argument('--stop',type=int,default=4)
    args = ap.parse_args()
    if args.prepare:
        prepare(args.prepare)
        write(HERE/'inputs.json',build(args.inputs))
        print(checked()[1])
    else:
        run(args.inputs,args.out,json.loads(args.model),args.stop)
