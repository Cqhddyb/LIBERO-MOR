"""Score proposed 7-axis actions on matched, teacher-supplied observations, not on rollouts."""
from collections import Counter
import math

import numpy as np


def _check(ok, why):
    if not ok:
        raise ValueError(why)


def _phases(phases):
    _check(isinstance(phases,(tuple,list)) and phases and all(type(x) is str and x for x in phases),
           'expected a phase name per evaluated action')
    return Counter(phases)


def measure(target, proposed, phases, radius=4):
    """Arrays are [T,7]. Targets are bounded, proposals are BEFORE clipping.

    Inputs must cover the same consecutive commands exactly once. A positive
    gripper means close; zero is not correct for either direction. The edges
    of the signed teacher command are scored separately, not as extra trials.
    """
    groups = _phases(phases)
    x,y = np.asarray(target), np.asarray(proposed)
    _check(x.shape == y.shape == (len(phases),7) and x.dtype.kind == y.dtype.kind == 'f' and
           np.isfinite(x).all() and np.isfinite(y).all(), 'nonfinite, misaligned or invalid commands')
    _check(type(radius) is int and radius > 0 and np.abs(x).max() <= 1 and np.all(x[:,6] != 0), 'target or radius')
    z = np.clip(y.astype(np.float64),-1.,1.)
    correct = np.sign(z[:,6]) == np.sign(x[:,6])
    rows = {}
    for phase,n in groups.items():
        ix = np.asarray(phases) == phase
        rows[phase] = dict(n=n, abs_error=np.abs(z[ix]-x[ix]).sum(0).tolist(),
                           zero_motion=np.abs(x[ix,:6].astype(np.float64)).sum(0).tolist(),
                           clipped=(np.abs(y[ix]) > 1).sum(0).tolist(),
                           sign_ok=int(correct[ix].sum()), close=int((z[ix,6] > 0).sum()),
                           neutral=int((z[ix,6] == 0).sum()))
    edges = []
    for i in np.flatnonzero(np.diff(np.sign(x[:,6]))) + 1:
        _check(radius <= i <= len(x)-radius, 'incomplete sign window')
        edges.append(dict(offset=int(i),direction='close' if x[i,6] > 0 else 'open',
                          before=int(correct[i-radius:i].sum()),after=int(correct[i:i+radius].sum())))
    return dict(phases=rows,edges=edges,radius=radius)


def _count(x,n):
    return type(x) is int and 0 <= x <= n


def _bounded(v,n,limit):
    return type(v) is list and len(v)==n and all(type(x) is float and 0 <= x <= limit for x in v)


def validate(doc, phases, edges, radius=4):
    """Check the expected phase counts and signed transitions (zero-based in the scored slice)."""
    groups = _phases(phases)
    _check(set(doc)=={'phases','edges','radius'} and type(radius) is int and radius>0 and
           type(doc['radius']) is int and doc['radius']==radius and set(doc['phases'])==set(groups), 'phase schema')
    for phase,n in groups.items():
        r = doc['phases'][phase]
        _check(set(r)==set('n abs_error zero_motion clipped sign_ok close neutral'.split()) and
               type(r['n']) is int and r['n']==n and _bounded(r['abs_error'],7,2*n) and
               _bounded(r['zero_motion'],6,n) and len(r['clipped'])==7 and all(_count(k,n) for k in r['clipped'])
               and all(_count(r[k],n) for k in ('sign_ok','close','neutral')) and
               r['neutral']+max(r['close'],r['sign_ok']) <= n, 'invalid phase totals')
    previous = -1
    for item, (t,direction) in zip(doc['edges'],edges,strict=True):
        _check(set(item)=={'offset','direction','before','after'} and type(item['offset']) is int and
               previous < t == item['offset'] and radius <= t <= len(phases)-radius and
               direction == item['direction'] and direction in ('close','open') and
               all(_count(item[k],radius) for k in ('before','after')), 'wrong edge or window')
        previous = t


def summarize(verified, include):
    """Pool verified results over selected phases. Report tick count separately from demos."""
    _check(verified and include and len(include)==len(set(include)), 'empty score or repeated phase')
    cells = [x['phases'][k] for x in verified for k in include]
    n = sum(q['n'] for q in cells)
    def avg(key,lo,hi):
        return math.fsum(v for q in cells for v in q[key][lo:hi]) / ((hi-lo)*n)
    return dict(trajectories=len(verified),ticks=n,xyz_mae=avg('abs_error',0,3),rot_mae=avg('abs_error',3,6),
                axis_mae=[avg('abs_error',i,i+1) for i in range(7)],
                zero_xyz=avg('zero_motion',0,3),zero_rot=avg('zero_motion',3,6),
                sign_ok=sum(q['sign_ok'] for q in cells),close=sum(q['close'] for q in cells),
                neutral=sum(q['neutral'] for q in cells),clipped=[sum(q['clipped'][i] for q in cells) for i in range(7)])
