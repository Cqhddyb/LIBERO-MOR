"""Two-finger geometry, not a grasp detector. Evaluator only; no policy labels or force cutoffs.

Use one record per control tick. Pass all contact points between the target and
its two fingers. A normal must point from the finger toward the object. All
positions and the body's vertical displacement are in metres in world axes.
"""
from __future__ import annotations

from itertools import product
from math import dist, fsum, hypot, isfinite

VERSION = 'atlas-finger-directions-v1'
SCALE = 1_000_000
LIMIT = SCALE//2


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _xyz(v):
    _require(type(v) in (list,tuple) and len(v) == 3 and
             all(type(x) in (float,int) and isfinite(x) for x in v), 'invalid 3-vector')
    return tuple(v)


def _dot(a,b):
    return max(-1., min(1., fsum(x*y for x,y in zip(a,b,strict=True))))


def _q(x):
    return round(SCALE*x)


def sample(contacts, *, centre, dz, direction=None):
    """Reduce pairs to conservative extrema. direction is +1/-1 along X or None.

    contacts = [(1 or 2, world point, oriented normal), ...]. Never choose the
    strongest point or average conflicting points on a fingertip.
    """
    centre = _xyz(centre)
    _require(type(dz) in (int,float) and isfinite(dz) and abs(dz) <= 10, 'height')
    _require(direction is None or (type(direction) is int and direction in (-1,1)), 'direction')
    sides = {1:[],2:[]}
    for side, pos, normal in contacts:
        _require(type(side) is int and side in sides, 'unknown finger')
        n = _xyz(normal)
        length = hypot(*n)
        _require(abs(length-1.) <= 1e-6, 'not a unit normal')
        sides[side].append((_xyz(pos), tuple(x/length for x in n)))
    left, right = sides.values()
    row = [_q(dz), len(left), len(right)]
    if not (left and right):
        return row+[None]*6
    dots, gaps, inward = [], [], []
    for (p,u),(q,v) in product(left,right):
        dots.append(_dot(u,v))
        length = dist(p,q)
        gaps.append(length)
        if length:
            axis = tuple((b-a)/length for a,b in zip(p,q,strict=True))
            inward.extend((_dot(u,axis), -_dot(v,axis)))
    row.extend((_q(min(dots)), _q(max(dots)), _q(min(gaps)), _q(min(inward)) if min(gaps) else None))
    if direction is None:
        return row+[None,None]
    pts = left+right
    return row+[_q(min((centre[0]-p[0])*direction for p,n in pts)), _q(min(n[0]*direction for p,n in pts))]


def classify(row, *, directed):
    """(contact category, all pairs facing in, all points behind & pushing along X)."""
    _require(type(directed) is bool and type(row) is list and len(row) == 9, 'bad record')
    z,l,r,lo,hi,gap,inward,back,forward = row
    _require(type(z) is int and abs(z) <= 10*SCALE and all(type(x) is int and x >= 0 for x in (l,r)), 'height/count')
    if not (l and r):
        _require(row[3:] == [None]*6, 'geometry without two fingers')
        return ('left' if l else 'right' if r else 'none'), False, False if directed else None
    def unit(x):
        return type(x) is int and abs(x) <= SCALE
    _require(unit(lo) and unit(hi) and lo <= hi and type(gap) is int and 0 <= gap <= 10*SCALE and
             (unit(inward) or (gap == 0 and inward is None)), 'bad contact extrema')
    if directed:
        _require(type(back) is int and abs(back) <= 10*SCALE and unit(forward), 'missing direction')
    else:
        _require(back is None and forward is None, 'unrequested direction')
    mode = 'aligned' if lo >= LIMIT else 'opposed' if hi <= -LIMIT else 'mixed'
    facing = mode == 'opposed' and gap >= 1000 and inward >= LIMIT
    same_side = (mode == 'aligned' and back >= 1000 and forward >= LIMIT) if directed else None
    return mode, facing, same_side


def first3(bits):
    streak = 0
    for t,x in enumerate(bits,1):
        streak = streak+1 if x else 0
        if streak >= 3:
            return t
    return None


def summarize(rows, *, directed, cut):
    """Timestamps are one-based. A bilateral episode can contain more than one category."""
    _require(type(rows) is list and type(cut) is int and 1 <= cut < len(rows), 'missing handback sample')
    items = [classify(r,directed=directed) for r in rows]
    bits = {name:[x[0] == name for x in items] for name in ('none','left','right','aligned','opposed','mixed')}
    bits['bilateral'] = [bool(l and r) for _,l,r,*_ in rows]
    bits['facing'] = [x[1] for x in items]
    bits['facing_lift'] = [x[1] and r[0] >= 30000 for x,r in zip(items, rows, strict=True)]
    if directed:
        bits['same_side'] = [x[2] for x in items]
    return dict(ticks={k:sum(v) for k,v in bits.items()}, first3={k:first3(v) for k,v in bits.items()},
                boundary=[list(x) for x in items[cut-1:cut+1]], peak_um=max(r[0] for r in rows))
