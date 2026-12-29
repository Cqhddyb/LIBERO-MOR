"""Two-presentation control for anonymous skills. Only consumes raw worker scores and an input manifest."""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import vla_diag_rua_skill_card as single
from vla_diag_rua_skill_choice import ROLES, digest, encode, need, read

SCHEMA = 'rua-opposite-binding-margin-v1'


def split(a,b):
    """a: A denotes the left skill. b: A denotes the right skill. Exact zero means no choice."""
    need(len(a)==len(b)==2 and all(type(x) in (int,float) and math.isfinite(x) for x in [*a,*b]),
         'two finite logits in each binding')
    d0,d1 = a[0]-a[1],b[0]-b[1]
    signal,symbol = (d0-d1)/2,(d0+d1)/2
    need(math.isfinite(signal) and math.isfinite(symbol),'unrepresentable margin')
    return dict(skill=signal,symbol=symbol,choice=None if signal==0 else int(signal<0))


def freeze(manifest,schedule,worker,evidence):
    chosen = single.freeze(manifest,schedule,worker,evidence)
    inputs = {r['question']:r for r in evidence['calls']}
    def cost(positions):
        keys = set(positions)
        return dict(logical=len(positions),unique=len(keys),wait_ns=sum(inputs[k]['wait_ns'] for k in keys),
                    local_ns=sum(inputs[k]['local_ns'] for k in keys))
    margins = []
    for q in manifest['positions']:
        row = {}
        for role in ROLES:
            x,y = q[role]
            item = split(inputs[x]['logits'],inputs[y]['logits'])
            need(x!=y or item['choice'] is None,'same input cannot prefer a physical skill')
            row[role] = dict(item,identical=x==y)
        margins.append(row)
    costs = {}
    all_keys = []
    for role in ROLES:
        pairs = [q[role] for q in manifest['positions']]
        both = [k for pair in pairs for k in pair]
        all_keys.extend(both)
        costs[role] = dict(A_is_left=cost([x for x,_ in pairs]),A_is_right=cost([y for _,y in pairs]),both=cost(both))
    total = cost(all_keys)
    need(all(chosen['cost'][k]==total[k] for k in chosen['cost']),'unaccounted worker calls')
    return dict(schema=SCHEMA,worker=worker,schedule=schedule,selection=digest(chosen),total=total,
                costs=costs,rows=margins)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('manifest',type=Path)
    ap.add_argument('answers',type=Path)
    ap.add_argument('--schedule',required=True)
    ap.add_argument('--worker',required=True)
    opts = ap.parse_args()
    print(encode(freeze(read(opts.manifest),opts.schedule,opts.worker,read(opts.answers))).decode())
