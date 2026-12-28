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


def from_mujoco(data, *, target_geoms, left_geoms, right_geoms, centre, dz, direction=None):
    """Read the current target contacts using evaluator-owned geom IDs, not object names.

    Explicit sets let the host cover multi-body targets. `centre` and `dz` use
    the same definitions as sample(). No simulator dependency at import time.
    """
    groups = []
    for group in (target_geoms,left_geoms,right_geoms):
        ids = list(group)
        _require(ids and all(type(x) is int and x >= 0 for x in ids) and len(ids)==len(set(ids)),
                 'missing or invalid geometry')
        groups.append(set(ids))
    objects,left,right = groups
    _require(not (objects & left or objects & right or left & right), 'overlapping contact owners')
    fingers = left | right
    points = []
    for k in range(int(data.ncon)):
        c = data.contact[k]
        a,b = map(int,c.geom)
        if b in objects and a in fingers:
            f, sign = a,1
        elif a in objects and b in fingers:
            f, sign = b,-1
        else:
            continue
        points.append((1 if f in left else 2, list(map(float,c.pos)), [sign*float(x) for x in c.frame[:3]]))
    return sample(points,centre=centre,dz=dz,direction=direction)


def event_card(packet):
    """One handback, no claim of success. Check continuity before reporting any streak."""
    _require(type(packet) is dict and set(packet)=={'schema','direction','horizon','handover','samples'} and
             packet['schema']==VERSION, 'unexpected packet')
    direction,horizon = packet['direction'],packet['horizon']
    _require(direction is None or (type(direction) is int and direction in (-1,1)), 'direction')
    _require(type(horizon) is int and horizon >= 3 and type(packet['samples']) is list
             and len(packet['samples'])==horizon, 'partial event history')
    signals = []
    for tick,entry in enumerate(packet['samples'],1):
        _require(type(entry) is list and len(entry)==2 and type(entry[0]) is int and entry[0]==tick,
                 'duplicate, missing or unordered tick')
        signals.append(entry[1])
    result = summarize(signals,directed=direction is not None,cut=packet['handover'])
    return dict(schema=VERSION, direction=direction, horizon=horizon, handover=packet['handover'],
                boundary_fields=['mode','inward_facing','same_side_push'], **result)


def example():
    """Synthetic transport example; deliberately has two-finger touch without inward opposition."""
    points = [(1,[-.01,.01,0.],[1.,0.,0.]),(2,[-.01,-.01,0.],[1.,0.,0.])]
    return dict(schema=VERSION,direction=1,horizon=6,handover=3,
                samples=[[t,sample(points if 2<=t<=4 else [],centre=[0.,0.,0.],dz=0.,direction=1)]
                         for t in range(1,7)])


if __name__ == '__main__':
    import argparse
    import json
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--example',action='store_true',help='print a synthetic input, not experimental data')
    mode.add_argument('--score',type=Path,help='trusted event packet, one row per control tick')
    args = parser.parse_args()
    output = example() if args.example else event_card(json.loads(args.score.read_bytes()))
    print(json.dumps(output,indent=2,allow_nan=False,sort_keys=True))
