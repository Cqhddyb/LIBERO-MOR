"""Which common deadlines would admit only one of two *already observed* completions?

Trusted host receipts, not agent self-reports. This is neither a live deadline test
nor a prediction of success under a new deadline. The pairing unit is a request.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import median

if __package__:
    from .vla_diag_rua_writer_check import compare_writers
    from .vla_diag_rua_live_handoff import blocks, require
else:
    from vla_diag_rua_writer_check import compare_writers
    from vla_diag_rua_live_handoff import blocks, require

VERSION = 'rua-ack-budget-parity-v1'
PATHS = ('DD','SD')


def digest(x):
    return sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def valid(x):
    return type(x) is str and re.fullmatch('[0-9a-f]{64}',x) and x!='0'*64


def freeze(plan):
    require(type(plan) is dict and set(plan)=={'schema','wall_ns','deadlines_ns','ticks','cut','chunk','pairs'}
            and plan['schema']==VERSION,'wrong plan schema')
    for path in PATHS:
        blocks(path,plan['cut'],ticks=plan['ticks'],chunk=plan['chunk'])
    cap,limits,pairs = plan['wall_ns'],plan['deadlines_ns'],plan['pairs']
    require(type(cap) is int and cap>0 and type(limits) is list and limits and
            all(type(t) is int and 0<t<=cap for t in limits) and limits==sorted(set(limits)) and limits[-1]==cap,
            'require ordered positive budgets ending at the real guard')
    require(type(pairs) is list and pairs and all(type(pair) is dict and set(pair)=={'condition','first',*PATHS}
            and pair['first'] in PATHS and all(valid(pair[k]) for k in ('condition',*PATHS)) for pair in pairs),
            'unbound request pair')
    require(len({p[k] for p in pairs for k in ('condition',*PATHS)})==3*len(pairs),'duplicate condition or ticket')
    return digest(plan)


def matched(plan, pair, arms):
    """Reject unlike comparisons before looking at time differences. Never score a missing arm."""
    require(type(arms) is dict and set(arms)==set(PATHS),'missing or extra arm')
    for name in PATHS:
        a = arms[name]
        require(type(a) is dict and set(a)=={'condition','ticket','physical','replay','wire','wall_ns','admitted'}
                and a['admitted'] is True and a['condition']==pair['condition'] and a['ticket']==pair[name]
                and type(a['wall_ns']) is int and a['wall_ns']==plan['wall_ns'],'unadmitted or unbound arm')
        x,w = a['physical'],a['wire']
        require(type(x) is dict and valid(x.get('commands_sha256')) and valid(x.get('states_sha256'))
                and valid(x.get('end')) and a['replay']==digest(x) and x['commands_sha256']==w['commands'],
                'missing or inconsistent replay')
        require(all(type(w.get(k)) is int and w[k]==plan[k] for k in ('cut','chunk','ticks')),
                'different command schedule')
    d,s = (arms[k] for k in PATHS)
    diff = compare_writers(d['wire'],s['wire'],wall_ns=plan['wall_ns'])
    require(d['replay']==s['replay'] and diff['identical_prefix'] and diff['identical_commands'] and
            not any(diff['frames_with_differences'].values()),'not an identical physical and command control')
    x,y = d['wire']['elapsed_ns'],s['wire']['elapsed_ns']
    return dict(condition=pair['condition'],first=pair['first'],DD=x,SD=y,queries=diff['queries'],
                returned=s['wire']['returned'],one_side_ns=[min(x,y)+1,max(x,y)] if x!=y else None)


def peak(rows):
    """Sweep closed integer intervals. Coalesce adjacent spans even if their members differ."""
    changes = Counter()
    for r in rows:
        span = r['one_side_ns']
        if span:
            start,last = span
            changes[start] += 1
            changes[last+1] -= 1
    active,best,ranges = 0,0,[]
    edges = sorted(changes)
    for a,b in zip(edges,edges[1:]):
        active += changes[a]
        if active>best:
            best,ranges = active,[]
        if active==best and best:
            if ranges and ranges[-1][1]+1==a:
                ranges[-1][1] = b-1
            else:
                ranges.append([a,b-1])
    return dict(pairs=best,inclusive_ns=ranges)


def summary(rows,limits):
    if not rows:
        return None
    delta = [r['SD']-r['DD'] for r in rows]
    cells = {}
    for t in limits:
        count = Counter((r['DD']<t,r['SD']<t) for r in rows)
        cells[str(t)] = dict(both=count[True,True],direct_only=count[True,False],
                             delegated_only=count[False,True],neither=count[False,False])
    return dict(n=len(rows),matched_queries=sum(r['queries'] for r in rows),returned=sum(r['returned'] for r in rows),
                sd_faster=sum(x<0 for x in delta),tied=delta.count(0),dd_faster=sum(x>0 for x in delta),
                median_sd_minus_dd_ns=median(delta),median_absolute_gap_ns=median(map(abs,delta)),
                max_disagreement=peak(rows),observed_by_deadline=cells)


def audit(plan,pin,records):
    require(freeze(plan)==pin,'plan digest mismatch')
    pairs = plan['pairs']
    require(type(records) is list and len(records)==len(pairs),'incomplete roster')
    rows = [matched(plan,pair,arms) for pair,arms in zip(pairs,records,strict=True)]
    limits = plan['deadlines_ns']
    return dict(schema=VERSION,plan=pin,evidence=digest(records),cut=plan['cut'],all=summary(rows,limits),
                by_first={k:summary([r for r in rows if r['first']==k],limits) for k in PATHS},rows=rows)


def load(path):
    def unique(items):
        require(len(items)==len(dict(items)),'duplicate JSON field')
        return dict(items)
    return json.loads(path.read_bytes(),object_pairs_hook=unique)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan',type=Path)
    parser.add_argument('--pin')
    parser.add_argument('--records',type=Path)
    a = parser.parse_args()
    require((a.pin is None)==(a.records is None),'provide both --pin and --records, or neither')
    plan = load(a.plan)
    if a.records is None:
        print(freeze(plan))
    else:
        print(json.dumps(audit(plan,a.pin,load(a.records)),sort_keys=True,indent=2,allow_nan=False))
