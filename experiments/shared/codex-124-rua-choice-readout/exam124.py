"""Same 48 blinded inputs, separate evidence contract for a single forward pass per item."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import infer124 as model
import card123 as native
import exam123 as e
from exam123 import encode, need, old, sha

HERE = Path(__file__).resolve().parent
VERSION = 'rua-conditional-ab-v1'


def choice(a,b):
    need(all(type(x) is float and math.isfinite(x) for x in (a,b)),'nonfinite logits')
    return 'A' if a>b else 'B' if b>a else 'INVALID'


def identity(size):
    return sha(encode(dict(protocol=VERSION,inputs=e.PANEL,reference=native.LEDGERS[size],policy=e.PINS[size],
                           worker=model.code())))


def check_reply(j,r):
    need(set(r)=={'query','prompt','request','input_tokens','a','b','top_in_ab','ms'} and
         all(r[k]==j[k] for k in ('query','prompt','request')) and type(r['input_tokens']) is int and
         r['input_tokens']>0 and ('input_tokens' not in j or r['input_tokens']==j['input_tokens']) and
         type(r['top_in_ab']) is bool and type(r['ms']) is float and math.isfinite(r['ms']) and r['ms']>0,
         'different input, token count or output fields')
    return choice(r['a'],r['b'])


def gate(size,info):
    ids,checks = info['button_token_ids'],info['checks']
    need(type(ids) is list and len(set(ids))==len(ids)==2 and all(type(k) is int and k>=0 for k in ids)
         and len(checks)==2 and info==dict(pin=e.PINS[size],torch=e.TORCH[size],transformers='4.57.6',
             device='cpu',threads=8,dtype='bfloat16',decoder='next_ab_sdpa',warmups=2,checks=checks,
             button_token_ids=ids,code=model.code()), 'unexpected readout environment')
    raw = model.synthetic()
    q,text,_ = model.unpack(raw)
    for reply in checks:
        check_reply(dict(query=q,prompt=sha(text.encode()),request=sha(raw)),reply)
    need(all(checks[0][k]==checks[1][k] for k in checks[0] if k!='ms'),'nonrepeatable scores')


def panel(size):
    spec = e.locked()
    ref = native.rebuilt.r.pinned(e.HERE/(size+'.json'),native.LEDGERS[size])
    pins = json.loads((e.HERE/'pilots.json').read_bytes())
    need(e.verify(spec,size,ref,48)==pins[size],'foreign reference')
    jobs = [dict(j,input_tokens=r['reply']['input_tokens']) for j,r in zip(spec['jobs'],ref['records'],strict=True)]
    return dict(spec,jobs=jobs),[r['reply']['button'] for r in ref['records']]


def verify(spec,size,doc,n):
    need(set(doc)=={'gates','records'} and len(doc['records'])==n and n in (4,48) and
         set(doc['gates'])=={r['gate'] for r in doc['records']},'missing decision or gate')
    for key,info in doc['gates'].items():
        gate(size,info)
        need(key==sha(encode(info)), 'wrong gate key')
    need(len({tuple(v['button_token_ids']) for v in doc['gates'].values()})==1,'changed token pair')
    pin = identity(size)
    for j,row in zip(spec['jobs'][:n],doc['records'],strict=True):
        need(set(row)=={'gate','reply','spec'} and row['spec']==pin,'incorrect model or panel')
        check_reply(j,row['reply'])
    return sha(encode(doc['records'][:4]))


def run(size,packets,out,cmd,stop,pilot):
    spec,_ = panel(size)
    if stop==48:
        need(pilot==verify(spec,size,e.load(out,4),4),'first four decisions not confirmed')
    else:
        need(stop==4 and not pilot and not out.exists(),'use an empty pilot path')
    old.run_panel(spec,identity(size),lambda info:gate(size,info),(spec['states'],packets),out,cmd,stop,
                  packet_fn=e.packet,verify_fn=check_reply)
    doc = e.load(out,stop)
    print(size,stop,verify(spec,size,doc,stop),sha(encode(doc)+b'\n'))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('size',choices=e.PINS)
    p.add_argument('packets',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--command',required=True,type=json.loads)
    p.add_argument('--stop',choices=(4,48),type=int,default=4)
    p.add_argument('--pilot')
    args = p.parse_args()
    run(args.size,args.packets,args.out,args.command,args.stop,args.pilot)
