"""Two-bin tool routing with the same words on physically exchanged targets.

Position labels refer to the front camera, never the order of the sentence.
The spatial key and mask moments are for the evaluator, not the agent.
"""
from collections import Counter

if __package__:
    from . import vla_diag_atlas_destination_square as square
else:
    import vla_diag_atlas_destination_square as square

VERSION = 'atlas-square-target-exchange-v1'
TOOLS = ('TT','TB','BT','BB')  # left, right: wooden tray or basket
MIN_GAP = 16


class Exchanged(square.DestinationSquare):
    def start(self,i):
        source = super().start(i)
        slots = source['slots_mm']
        slots[self.a],slots[self.b] = slots[self.b],slots[self.a]
        return dict(source,start_id=f'{VERSION}--{self.id}--s0')

    def compile(self,i,goal):
        m,body = super().compile(i,goal)
        return dict(m,schema=VERSION,scene_task_id=m['start_id']+'--'+goal),body


SCENES = {k:Exchanged(s.arena,s.a,s.b) for k,s in square.SCENES.items()}


def orientation(area,sums):
    """Return first named object on left (+1), right (-1), or unresolved (0)."""
    if (len(area)!=5 or len(sums)!=2 or any(type(n) is not int or n<0 for n in [*area,*sums])
            or sum(area)>256**2 or any(s>255*n for n,s in zip(area[:2],sums,strict=True))):
        raise ValueError('invalid pixel counts or first moments')
    a,b = area[:2]
    if not a*b:
        return 0
    numerator = a*sums[1]-b*sums[0]
    if abs(numerator)<MIN_GAP*a*b:
        return 0
    return 1 if numerator>0 else -1


def route(goal,side):
    if goal not in square.GOALS or type(side) is not int or side not in (-1,1):
        raise ValueError('need an unambiguous spatial key')
    return ''.join('T' if k[1]=='p' else 'B' for k in goal.split('-'))[::side]


def score(pairs,decisions):
    """Per-start two-layout assignment checks; no credit through a missing response."""
    totals = {k:Counter(correct=0,both=0,same_valid_tool=0,invalid=0,pairs=0) for k in ('split','shared')}
    complete = 0
    if not pairs or len(pairs)!=len(decisions):
        raise ValueError('incomplete input')
    for pair,answers in zip(pairs,decisions,strict=True):
        if type(pair) is not list or len(pair)!=2 or pair[0]!=-pair[1] or set(answers)!=set(square.GOALS):
            raise ValueError('not one exchanged square')
        full = True
        for g in square.GOALS:
            calls = answers[g]
            if type(calls) is not list or len(calls)!=2 or not all(k in (*TOOLS,'INVALID') for k in calls):
                raise ValueError('missing or unknown reply')
            ref = [route(g,side) for side in pair]
            s = totals['split' if g in square.SPLIT else 'shared']
            s.update(pairs=1,correct=sum(a==b for a,b in zip(calls,ref,strict=True)),both=int(calls==ref),
                     same_valid_tool=int(calls[0]==calls[1] and calls[0] in TOOLS),invalid=calls.count('INVALID'))
            full &= calls==ref
        complete += full
    return dict(starts=len(pairs),all_eight=complete,opportunities=8*len(pairs),
                selected_correct=sum(s['correct'] for s in totals.values()),
                by_goal={k:dict(v) for k,v in totals.items()},physical_success=None)
