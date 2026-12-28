"""Evaluator-side two-finger evidence for one tracked target. Does not adjudicate success.

Use the hand-back interface for an actual return boundary. This interface
requires no hand-back, object ID, skill name, model name or task outcome.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

if __package__:
    from . import vla_diag_contact_geometry as g
else:
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import vla_diag_contact_geometry as g

VERSION = 'atlas-target-contact-v1'
NAMES = ('bilateral','opposed','facing','facing_lift')
STAGES = ('no_B','B_no_O','O_no_F','F_no_L','L')


def measure(samples):
    """Three consecutive control samples; prior dual touch is rearmed by three off ticks."""
    if type(samples) is not list or len(samples) < 3:
        raise ValueError('need at least three consecutive samples')
    observations = [g.classify(r,directed=False) for r in samples]
    labels = (*NAMES,'aligned','mixed','bilateral_lift')
    streak = dict.fromkeys(labels,0)
    first = dict.fromkeys(labels,None)
    touch, grips, active, missing = None, [], False, 0
    for t, (r,(mode,facing,_)) in enumerate(zip(samples,observations,strict=True),1):
        if mode != 'none' and touch is None:
            touch = t
        bilateral = mode in ('aligned','opposed','mixed')
        raised = r[0] >= 30000
        flags = (bilateral, mode=='opposed', facing, facing and raised, mode=='aligned', mode=='mixed',
                 bilateral and raised)
        for name,value in zip(labels,flags,strict=True):
            streak[name] = streak[name]+1 if value else 0
            if streak[name] == 3 and first[name] is None:
                first[name] = t
        missing = 0 if bilateral else missing+1
        if active and missing >= 3:
            active = False
        if not active and streak['bilateral'] >= 3:
            grips.append(t)
            active = True
    seen = {k:v is not None for k,v in first.items()}
    seen['raised_without_facing_lift'] = seen['bilateral_lift'] and not seen['facing_lift']
    name = next((stage for stage,key in zip(STAGES,NAMES) if not seen[key]),'L')
    return dict(touch=touch,grips=grips,stage=name,first3=first,**seen)


def score(packet):
    """Paired records are [one-based step, geometry.sample(..., direction=None)]."""
    if type(packet) is not dict or set(packet)!={'schema','geometry','horizon','samples'} or \
            packet['schema']!=VERSION or packet['geometry']!=g.VERSION:
        raise ValueError('unexpected target-contact packet')
    horizon, frames = packet['horizon'], packet['samples']
    if type(horizon) is not int or type(frames) is not list or horizon != len(frames):
        raise ValueError('incomplete declared horizon')
    for i,slot in enumerate(frames,1):
        if type(slot) is not list or len(slot)!=2 or type(slot[0]) is not int or slot[0]!=i:
            raise ValueError('missing, duplicated or misordered control tick')
    return dict(schema=VERSION, geometry=g.VERSION, horizon=horizon, **measure([row for _,row in frames]))


def example():
    # Both fingers touch throughout ticks 2–4. The normals oppose, but the
    # points are too far apart along Y for both contacts to face each other.
    pts = [(1,[-.005,0.,0.],[1.,0.,0.]),(2,[.005,.03,0.],[-1.,0.,0.])]
    frames = []
    for t in range(1,7):
        held = 2 <= t <= 4
        frames.append([t,g.sample(pts if held else [],centre=[0.,0.,0.],dz=.035 if held else 0.)])
    return dict(schema=VERSION,geometry=g.VERSION,horizon=6,samples=frames)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    op = parser.add_mutually_exclusive_group(required=True)
    op.add_argument('--example',action='store_true',help='print synthetic example input')
    op.add_argument('--score',type=Path,help='read a complete packet from the evaluator')
    args = parser.parse_args()
    result = example() if args.example else score(json.loads(args.score.read_bytes()))
    print(json.dumps(result,sort_keys=True,allow_nan=False,indent=2))
