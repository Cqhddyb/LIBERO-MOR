"""Paired camera-cost analysis. No dependency on the simulator or on a model."""
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
PARENT = 'd728b2378479ef7dcf6d36542785cbdbcc18d1e0d8d953f0908cdc74ed0b94df'
SCHEDULE = ((0,1,3,2),(1,2,0,3),(2,3,1,0),(3,0,2,1))
NAMES = ('per_read','shared_pixels','shared_renderer','both')


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def pin(x):
    return sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def check_parent(dev):
    need(pin(dev)==PARENT and len(dev)==len({r['physical'] for r in dev})==16 and
         all(r['index']==i and r['replay']['ticks']==840 and len(r['receipt']['decisions'])==2
             for i,r in enumerate(dev)), 'wrong development receipts')
    return dev


def public():
    path = HERE.parent/'codex-300-rua-live-split'/'dev.json.gz'
    return check_parent(json.loads(gzip.decompress(path.read_bytes())))


def plan():
    return dict(protocol='return-camera-cost-v1',parent=PARENT,workers=4,
                orders=[list(SCHEDULE[i%4]) for i in range(16)],calls=0,ticks=840)


def validate(i,mode,row,ref):
    need(set(row)=={'position','mode','calls','close_ns','wall_ns','replay'} and
         (row['position'],row['mode'])==(i,mode) and type(row['mode']) is type(row['position']) is int and
         pin(row['replay'])==pin(ref['replay']),'mismatched path')
    need(type(row['close_ns']) is type(row['wall_ns']) is int and row['close_ns']>0,'invalid clock')
    calls = row['calls']
    for k,v in enumerate(calls):
        expected = dict(tick=280*(k+1),created=(int(k==0) if mode>=2 else 2-mode%2),
                        produced=2-mode%2,hit=bool(mode%2))
        need(type(v['ns']) is int and v['ns']>0 and pin(v)==pin(dict(expected,ns=v['ns'])),'wrong camera usage')
    total = sum(x['ns'] for x in calls)+row['close_ns']
    need(len(calls)==2 and row['wall_ns']>=total,'inconsistent measurement')
    return dict(camera=total,wall=row['wall_ns'])


def compare(a,b):
    need(len(a)==len(b)==16 and min(a+b)>0,'need complete paired durations')
    change = [x-y for x,y in zip(a,b)]
    return dict(faster=sum(x>0 for x in change),slower=sum(x<0 for x in change),tied=change.count(0),
                saved_ns=sum(change),median_saving_ns=median(change),ratio_of_totals=sum(b)/sum(a),
                median_paired_ratio=median(y/x for x,y in zip(a,b)))


def report(data,dev):
    check_parent(dev)
    need(len(data)==16 and all(len(group)==4 for group in data),'missing or repeated cell')
    visits = Counter()
    values = {x:[[] for _ in NAMES] for x in ('camera','wall')}
    for i,group in enumerate(data):
        for rank,row in enumerate(group):
            k = SCHEDULE[i%4][rank]
            v = validate(i,k,row,dev[i])
            visits[k,rank] += 1
            for x in values:
                values[x][k].append(v[x])
    need(len(visits)==16 and set(visits.values())=={4},'unbalanced sequence')
    modes = {}
    for k,name in enumerate(NAMES):
        use = [v for group in data for row in group if row['mode']==k for v in row['calls']]
        modes[name] = dict(renders=sum(v['produced'] for v in use),contexts=sum(v['created'] for v in use),
                           hits=sum(v['hit'] for v in use),**{x:dict(median_ns=median(y[k]),total_ns=sum(y[k]))
                                                             for x,y in values.items()})
    contrasts = {NAMES[a]+'_to_'+NAMES[b]:{x:compare(seq[a],seq[b]) for x,seq in values.items()}
                 for a,b in ((0,1),(0,2),(0,3),(1,3),(2,3))}
    return dict(plan=pin(plan()),ledger=pin(data),baseline_tapes=16,physical_replays=64,ticks=64*840,
                modes=modes,paired=contrasts,model_calls=0,new_scored_episodes=0,score=None)


if __name__=='__main__':
    if sys.argv[1:]==['plan']:
        public()
        print(pin(plan()))
    else:
        need(sys.argv[1:]==['verify'],'plan or verify')
        rows = json.loads((HERE/'measurements.json').read_bytes())
        doc = report(rows,public())
        need(pin(doc)==pin(json.loads((HERE/'card.json').read_bytes())),'summary mismatch')
        print(pin(doc),doc['paired']['per_read_to_both'])
