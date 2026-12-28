"""Read only archived dial commands. Never issue the already captured slot zero."""
import argparse
from pathlib import Path

import card211 as c
from card211 import HERE, old, render, need, save, read, encode, sha

PLAN = 'e4241769979e938a919ff2997c7dc86944c84f28fd700ef60dcbcf9a482ae40c'


def admission(pin):
    need(c.locked()==PLAN and not any((HERE/f).exists() for f in ('rest.json','card.json')),
         'changed or sealed panel')
    rows = [old.rejection()]
    if pin is None:
        need(not (HERE/'pilot.json').exists(),'pilot sealed')
        return c.plan()['pilot'],rows
    rows.extend(read(HERE/'pilot.json',pin))
    c.report(rows,True)
    return c.plan()['rest'],rows


def run(root,roots,first,pin):
    need(set(roots)=={208,209} and roots[208]!=roots[209] and all(not root.is_relative_to(q)
         and not q.is_relative_to(root) for q in (first,*roots.values())),'archive overlap')
    ids,earlier = admission(pin)
    c.check(0,earlier[0],render.first_bytes(first))
    tapes = {i:render.inputs(i,roots) for i in ids}
    root.mkdir(parents=True)
    save(root/'assignment.json',dict(plan=PLAN,indices=ids,pilot=pin))
    render.base.initialize(root)
    rows = []
    for i in ids:
        row,raw = render.capture_record(root,i,tapes[i])
        c.check(i,row,raw)
        save(root/str(i)/'verified.json',row)
        rows.append(row)
        print('verified',i,sha(encode(row)),flush=True)
    result = c.report(earlier+rows,pin is None)
    save(root/'views.json',rows)
    c.display(result)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    for k in ('a','b','first'):
        ap.add_argument('--'+k,type=Path,required=True)
    phase = ap.add_mutually_exclusive_group(required=True)
    phase.add_argument('--pilot',action='store_true')
    phase.add_argument('--pin')
    args = ap.parse_args()
    run(args.root.resolve(),{208:args.a.resolve(strict=True),209:args.b.resolve(strict=True)},
        args.first.resolve(strict=True),args.pin)
