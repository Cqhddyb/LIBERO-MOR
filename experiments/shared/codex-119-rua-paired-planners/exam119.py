"""Recheck the 8B source and dispatch never-before-run 2B requests on exactly its physical panel."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import infer119 as model
import card118 as old
import exam118 as exam
from exam118 import encode, need, sha

HERE = Path(__file__).resolve().parent
REFERENCE = '478b51dd2ca590d659000e7680e2c5b0d4c4232ec76f5049fb83c12a5b90ed3f'
MODEL = '89644892e4d85e24eaac8bacfd4f463576704203'


def panel():
    prior = old.check()
    spec,pin = exam.checked()
    need(pin==old.PIN and prior['ledger']==REFERENCE and prior['discriminating']['n']==6
         and MODEL==model.wire.PIN!=spec['policy'], 'changed panel or checkpoint')
    # 118 binds the source observations; 119 has a distinct run identity.
    return spec,sha(encode(dict(source=pin,model=MODEL,code=model.code())))


def gate(info):
    need(info['pin']==MODEL and info['torch']=='2.11.0+cu130' and info['code']==model.code(),
         'wrong worker, stack or snapshot')
    checks = info['checks']
    need(len(checks)==2 and info==dict(pin=MODEL,torch='2.11.0+cu130',transformers='4.57.6',device='cpu',threads=8,
         dtype='bfloat16',decoder='greedy_sdpa',warmups=2,checks=checks,max_new_tokens=12,code=model.code()),
         'wrong inference profile')
    raw = model.synthetic()
    q,text,_ = model.unpack(raw)
    for r in checks:
        exam.verify(dict(query=q,prompt=sha(text.encode()),request=sha(raw)),r)
    need(all(checks[0][k]==checks[1][k] for k in checks[0] if k!='ms'),'unstable synthetic decisions')


def verify(spec,identity,doc,n):
    need(set(doc)=={'gates','records'} and len(doc['records'])==n and n in (4,24), 'incomplete run')
    need(set(doc['gates'])=={r['gate'] for r in doc['records']}, 'missing or unrelated worker')
    for key,info in doc['gates'].items():
        gate(info)
        need(key==sha(encode(info)), 'gate mismatch')
    for j,r in zip(spec['jobs'][:n],doc['records'],strict=True):
        need(set(r)=={'gate','reply','spec'} and r['spec']==identity, 'foreign ledger')
        exam.verify(j,r['reply'])
    return sha(encode(doc['records'][:4]))


def load(folder,n):
    need(not list(folder.glob('*.pending')) and len(list(folder.glob('*.json')))==n,'missing or pending')
    return dict(records=[json.loads((folder/f'{i:02d}.json').read_bytes()) for i in range(n)],
                gates={p.stem:json.loads(p.read_bytes()) for p in folder.glob('*.gate')})


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inputs',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--model',type=json.loads,required=True,help='trusted worker argv as JSON')
    parser.add_argument('--stop',type=int,choices=(4,24),default=4)
    args = parser.parse_args()
    spec,identity = panel()
    exam.run_panel(spec,identity,gate,args.inputs,args.out,args.model,args.stop)
    doc = load(args.out,args.stop)
    print('pilot',verify(spec,identity,doc,args.stop))
