"""Aligned signed gripper windows. An input intervention is not a physical rollout."""
from itertools import chain
import math

import numpy as np

MODES = ('old','switch','updated','stale')


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def measure(positive, old, switch, updated, stale):
    """First two cover [s,s+4); last two [s+1,s+4). Decode before calling."""
    check(type(positive) is bool,'expected gripper direction')
    correct={}
    values={}
    for k,n,a in zip(MODES,(4,4,3,3),(old,switch,updated,stale),strict=True):
        a=np.asarray(a)
        check(a.shape==(n,7) and a.dtype.kind=='f' and np.isfinite(a).all(),'bad action window')
        v=np.clip(a.astype(np.float64),-1.,1.)
        values[k]=v
        correct[k]=''.join('1' if ok else '0' for ok in (v[:,6]>0 if positive else v[:,6]<0))
    diff=np.abs(values['updated']-values['stale'])
    return dict(correct=correct,stale_absolute=diff.sum(0).tolist(),nonidentical=int(np.any(diff>0,axis=1).sum()))


def validate(r):
    check(set(r)=={'correct','stale_absolute','nonidentical'} and set(r['correct'])==set(MODES), 'bad channels')
    for k,n in zip(MODES,(4,4,3,3),strict=True):
        v=r['correct'][k]
        check(type(v) is str and len(v)==n and not set(v)-set('01'),'bad direction bits')
    n=r['nonidentical']
    ds=r['stale_absolute']
    check(type(n) is int and 0<=n<=3 and type(ds) is list and len(ds)==7 and
          all(type(x) is float and 0<=x<=2*n for x in ds) and bool(n)==any(ds),'invalid command differences')
    check(sum(a!=b for a,b in zip(r['correct']['updated'],r['correct']['stale'],strict=True))<=n,
          'more changed judgments than changed actions')


def summarize(rows):
    check(type(rows) is list and rows,'no aligned observations')
    for row in rows:
        validate(row)
    def counts(n,names):
        data={k:[r['correct'][k][-n:] for r in rows] for k in names}
        summary={k:dict(correct=sum(s.count('1') for s in v),complete=v.count('1'*n)) for k,v in data.items()}
        pairs={}
        for j,start in enumerate(names):
            for end in names[j+1:]:
                sides=list(zip(chain.from_iterable(data[start]),chain.from_iterable(data[end]),strict=True))
                pairs[start+'_to_'+end]=dict(gained=sides.count(('0','1')),lost=sides.count(('1','0')))
        return dict(positions=n*len(rows),counts=summary,changes=pairs)
    return dict(demos=len(rows),first_four=counts(4,MODES[:2]),last_three=counts(3,MODES),
                stale_mae=[math.fsum(r['stale_absolute'][i] for r in rows)/(3*len(rows)) for i in range(7)],
                changed=sum(r['nonidentical'] for r in rows))
