"""Independently recheck physical outcomes and absolute-time scheduling. No dispatch path."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-426-rua-measured-wait-intervention')]
import paired431 as p
from paired431 import digest,canonical,need,read,save
import vla_diag_rua as rua
from audit426 import grade


def recount(trace):
    """Map each complete block to its write interval, then fill unowned slots."""
    step = 50_000_000
    pending, owners, grants = Counter(), ['hold']*280, []
    offset = 0
    for r in trace['rows']:
        need(r['frame']==offset, 'wrong camera origin')
        begin = min(280,(r['seen']-1)//step)
        end = min(280,begin+20)
        need(offset<=begin and begin==r['first'] and end-begin==r['count'], 'wrong dispatch length')
        if r['writer']=='skill' and end>begin:
            grants.append(end)
        intervals = [(r[k],r[v],k) for k,v in [('upper','answer'),('skill','result'),('render','images'),
                                               ('snapshot','frozen')]]
        for tick in range(offset,begin):
            witnesses = [k for a,b,k in intervals if a <= (tick+1)*step < b]
            need(len(witnesses)<=1, 'ambiguous wait')
            pending[witnesses[0] if witnesses else 'host'] += 1
        owners[begin:end] = [r['writer']]*(end-begin)
        offset = end
    need(offset==280 and [g['end'] for g in trace['grants']]==grants,'missing grant or tail')
    next_tick = Counter(owners[t] if t<280 else 'terminal' for t in grants)
    for i,(w,c) in enumerate(zip(trace['writes_ns'],trace['confirmed_ns'],strict=True),1):
        need(w//step==i==c//step and w<c, 'unqualified physics')
    return Counter(owners),pending,next_tick


def verify(archive,phases):
    cat = p.h.catalog(archive)
    plan = p.locked(cat)
    rows,comparisons,seals = [],[],{}
    for phase in phases:
        report = p.check(cat,plan,phase)
        seals[phase] = read(HERE/(phase+'.seal.json'))
        units = json.loads(gzip.decompress((HERE/(phase+'.json.gz')).read_bytes()))['units']
        s, = p.h.pairs.select(cat,[p.PHASES[phase]])
        gaps = s['screen']['start']['gaps_um']
        for u,r in zip(units,report['rows'],strict=True):
            z = u['motion']['signals']
            side = r['side']
            outcome = grade(z,gaps[side],side)
            need(all(r[k]==v for k,v in outcome.items()) and
                 grade(z,gaps[1-side],1-side)['strict']==r['opposite'], 'physical decision mismatch')
            owners,pending,following = recount(u['trace'])
            a = r['clock']
            need(owners['hold']==a['holds']==sum(pending.values()) and
                 owners['skill']==a['skill'] and owners['direct']==a['direct'] and
                 following==Counter(a['next_tick']) and pending==Counter(a['pending']), 'clock disagreement')
            rows.append(r)
        comparisons.extend(report['comparisons'])
    return dict(scope='registered-online-feedback-positive-control',requests=len(rows)//4,
                measured=len(rows),replayed=len(rows),ticks=len(rows)*280,vlm_queries=0,stage7_score=None,
                cells=p.summarize(rows),comparisons=comparisons,rows=rows,seals=seals)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--pairs-zip',type=Path)
    cli.add_argument('--pilot',action='store_true')
    cli.add_argument('--out',type=Path)
    args = cli.parse_args()
    with rua.archive402(args.pairs_zip) as archive:
        result = verify(archive,['pilot'] if args.pilot else p.PHASES)
    if args.out:
        save(args.out,result)
    print(canonical(result['cells']))
    print('SHA-256',digest(result))
