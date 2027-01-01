"""Recount wakeup, physics service and slack separately from the five valid earlier episodes."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/'codex-431-rua-online-feedback-parity'), str(HERE.parents[2]/'scripts')]
import missing431 as prev
import vla_diag_rua_host_jitter as host
from vla_diag_rua_tick_audit import STEP, N, audit
from vla_diag_pair_host import need, save, read, canonical, digest

CLOCK = '6aa0cc28b9dc6a9df01c5e7efba3db66a12062e79ea1505d051d870bc64c4bba'
CARD = '74f00d87f2ec8724cd30be1bbabb0f2e7027d73d901da3e76c25ffaa0cf71b13'


def ticks(trace, hybrid):
    status = audit(trace,20,hybrid)
    owners = ['hold']*N
    for row in trace['rows']:
        i,k = row['first'],row['count']
        owners[i:i+k] = [row['writer']]*k
    need(len(owners)==N and all(owners.count(k)==status['holds' if k=='hold' else k] for k in ('skill','hold','direct')),'writer mismatch')
    for i,(owner,w,c) in enumerate(zip(owners,trace['writes_ns'],trace['confirmed_ns'],strict=True),1):
        yield dict(tick=i,owner=owner,lag=w-i*STEP,service=c-w,slack=(i+1)*STEP-c)


def physical(archive):
    cat = prev.h.catalog(archive)
    plan = prev.p.locked(cat)
    units = json.loads(gzip.decompress(prev.BLOB.read_bytes()))
    card = prev.audit(cat,plan,units)
    need(digest(card)==CARD and card==read(prev.CARD), 'changed incomplete pilot')
    windows,packets,waiting = [],{},Counter()
    for unit,row in zip(units,card['rows'],strict=True):
        if row['strict'] is None:
            continue
        t = unit['trace']
        windows.extend(dict(key=row['key'],**r) for r in ticks(t,row['arm'].startswith('hybrid')))
        packets[row['arm'],row['side']] = t['rows']
        waiting.update(row['clock']['pending'])
    need(len(windows)==1400 and all(r['lag']+r['service']+r['slack']==STEP for r in windows), 'not one clock')
    by_owner = {}
    for name in ('hold','direct','skill','all'):
        ws = [w for w in windows if name=='all' or w['owner']==name]
        worst = min(ws,key=lambda w:w['slack'])
        by_owner[name] = dict(ticks=len(ws), tightest=worst, under_1ms=sum(w['slack']<1_000_000 for w in ws),
                              **{k:host.distribution([w[k] for w in ws]) for k in ('lag','service','slack')})
    paths = []
    for side in (0,1):
        a,b = [packets[k+'_clean',side] for k in ('direct','hybrid')]
        count = [sum(r['writer']!='unasked' for r in cell) for cell in (a,b)]
        proposals = [[r['selected'] for r in cell if r['writer'] in ('direct','skill')] for cell in (a,b)]
        common = min(map(len,proposals))
        n = next((j for j in range(common) if proposals[0][j]!=proposals[1][j]),common)
        paths.append(dict(side=side,captures=[len(a),len(b)],upper_requests=count,proposals=list(map(len,proposals)),
                          common_prefix=n,equal_all_issued=proposals[0]==proposals[1],
                          delivered=[sum(r['count'] for r in cell) for cell in (a,b)]))
    return dict(scope='valid-host-ticks-only',pilot=CARD,registered=card['registered'],issued=card['issued'],
                eligible=card['replayed'],host_overrun=card['host_overrun'],unissued=card['unissued'],
                miss_decomposition=None,by_owner=by_owner,pending=dict(waiting),clean_pairs=paths)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--pairs-zip',type=Path)
    cli.add_argument('--out',type=Path)
    args = cli.parse_args()
    measure = read(HERE/'jitter.json')
    result = host.verify(measure,CLOCK)
    need(measure['python']=='3.10.22','changed timer runtime')
    with prev.independent.rua.archive402(args.pairs_zip) as archive:
        observed = physical(archive)
    summary = dict(artificial_timer=CLOCK,timer_only=result,prior_physics=observed)
    if args.out:
        save(args.out,summary)
    print(canonical(observed))
    print('SHA-256',digest(summary))
