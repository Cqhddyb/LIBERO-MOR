"""Dispatch a pinned visual-switch panel to a trusted two-view worker. Never retry pending inputs."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from panel123 import HERE, encode, need, old, packet, panel, sha, wire
import infer123 as model

PANEL = '542ef475f10bf0bbe018e2808419bf4031aae390e7d644bae652d2f3a767240e'
PINS = {'2b':wire.PIN,'8b':old.PIN}
TORCH = {'2b':'2.11.0+cu130','8b':'2.11.0+cu128'}


def identity(size):
    return sha(encode(dict(panel=PANEL,policy=PINS[size],worker=model.code())))


def locked():
    spec = panel()
    need(sha(encode(spec)+b'\n')==PANEL,'unregistered jobs')
    return spec


def gate(size,info):
    checks = info['checks']
    need(len(checks)==2 and info==dict(pin=PINS[size],torch=TORCH[size],transformers='4.57.6',device='cpu',threads=8,
         dtype='bfloat16',decoder='greedy_sdpa',warmups=2,checks=checks,max_new_tokens=12,code=model.code()),
         'wrong worker code, snapshot or inference stack')
    sample = model.synthetic()
    query,text,_ = model.unpack(sample)
    for r in checks:
        old.verify(dict(query=query,prompt=sha(text.encode()),request=sha(sample)),r)
    need(all(checks[0][k]==checks[1][k] for k in checks[0] if k!='ms'),'nondeterministic warmup')


def verify(spec,size,doc,n):
    need(set(doc)=={'gates','records'} and len(doc['records'])==n and n in (4,48) and
         set(doc['gates'])=={r['gate'] for r in doc['records']},'incomplete run or unrelated session')
    for key,info in doc['gates'].items():
        gate(size,info)
        need(key==sha(encode(info)),'wrong gate key')
    expected = identity(size)
    for j,r in zip(spec['jobs'][:n],doc['records'],strict=True):
        need(set(r)=={'gate','reply','spec'} and r['spec']==expected,'wrong experiment')
        old.verify(j,r['reply'])
    return sha(encode(doc['records'][:4]))


def load(folder,n):
    need(not list(folder.glob('*.pending')) and len(list(folder.glob('*.json')))==n,'missing or pending decision')
    return dict(records=[json.loads((folder/f'{i:02d}.json').read_bytes()) for i in range(n)],
                gates={p.stem:json.loads(p.read_bytes()) for p in folder.glob('*.gate')})


def run(size,packets,out,cmd,stop,pilot):
    spec = locked()
    if stop==48:
        need(pilot==verify(spec,size,load(out,4),4),'first four decisions not confirmed')
    else:
        need(stop==4 and not pilot and not out.exists(),'use an empty pilot path')
    old.run_panel(spec,identity(size),lambda info:gate(size,info),(spec['states'],packets),out,cmd,stop,packet_fn=packet)
    doc = load(out,stop)
    print(size,stop,verify(spec,size,doc,stop),sha(encode(doc)+b'\n'))


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('size',choices=PINS)
    ap.add_argument('packets',type=Path)
    ap.add_argument('out',type=Path)
    ap.add_argument('--command',required=True,type=json.loads)
    ap.add_argument('--stop',choices=(4,48),type=int,default=4)
    ap.add_argument('--pilot')
    a = ap.parse_args()
    run(a.size,a.packets,a.out,a.command,a.stop,a.pilot)
