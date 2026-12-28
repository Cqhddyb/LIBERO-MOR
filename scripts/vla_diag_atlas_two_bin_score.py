"""Evaluator-only process checks on the two-bin bank; neither destination is a plate."""
from __future__ import annotations

from math import isfinite

if __package__:
    from . import vla_diag_atlas_two_bins as bins
    from . import vla_diag_atlas_metrics as metrics
    from .vla_diag_atlas_pack_score import ATOMS, HORIZON, checked_columns
else:
    import vla_diag_atlas_two_bins as bins
    import vla_diag_atlas_metrics as metrics
    from vla_diag_atlas_pack_score import ATOMS, HORIZON, checked_columns

need = metrics.need


def score(scene_id, goal, streams):
    """Order-independent joint score; direct support and reversal are separate checks."""
    need(scene_id in bins.SCENES and goal in bins.BRANCHES,'unregistered two-bin request')
    s = bins.SCENES[scene_id]
    a,b,tray,basket,spare = names = list(map(bins.base.inst,s.objects))
    need(set(streams)=={'atoms','fingers','collateral'},'unexpected observations')
    atoms,fingers,other = (streams[k] for k in ('atoms','fingers','collateral'))
    checked_columns(atoms,ATOMS)
    checked_columns(fingers,names)
    need(set(other)=={'by_body','contact_ticks','minimal_effect'} and set(other['by_body'])=={spare},
         'only the bystander is not an intended receiver or target')
    body = other['by_body'][spare]
    n = other['contact_ticks']
    need(set(body)=={'max_mm','max_deg','contact_ticks','within_limits'} and
         type(n) is int and type(body['contact_ticks']) is int and body['contact_ticks']==n and
         sum(v!='0' for v in fingers[spare])<=n<=HORIZON and
         all(type(body[k]) in (int,float) and isfinite(body[k]) and body[k]>=0 for k in ('max_mm','max_deg')),
         'invalid contact or displacement record')
    within = body['max_mm']<=10+1e-9 and body['max_deg']<=10+1e-9
    minimal = n<=2 and within
    need(body['max_deg']<=180 and body['within_limits'] is within and other['minimal_effect'] is minimal,
         'wrong collateral verdict')
    goals = goal.split('-')
    x,y = (atoms[k] for k in goals)
    together = [u in '13' and v in '13' for u,v in zip(x,y,strict=True)]
    masks = [{k:int(v[i]) for k,v in fingers.items() if v[i]!='0'} for i in range(HORIZON)]
    verdict = metrics.score_episode_events(together,masks,primary_targets=[a,b],allowed_receivers=[tray,basket])
    released = fingers[a].endswith('0'*10) and fingers[b].endswith('0'*10)
    supported = x.endswith('3'*10) and y.endswith('3'*10)
    wrong = any(c in '13' for k in set(ATOMS)-set(goals) for c in atoms[k][-10:])
    return dict(strict=verdict['strict'],strict20=verdict['strict20'],followed=verdict['followed'],
                tolerant=verdict['goal_maintained'] and released and minimal,other_run3=verdict['other_run3'],
                supported=supported,reversed_predicate=wrong,
                first_strict=verdict['strict_first'],lost=verdict['endpoint_strict_loss'])


def witness(scene_id,goal,streams,events):
    """Only the fixed geometry control has this A-then-B order constraint."""
    flags = score(scene_id,goal,streams)
    s = bins.SCENES[scene_id]
    need(type(events) is list and len(events)==2,'missing segment')
    for i,(obj,event) in enumerate(zip((s.a,s.b),events,strict=True)):
        digits = streams['fingers'][bins.base.inst(obj)][i*280:(i+1)*280]
        start = digits.find('333')
        need(type(event) is list and len(event)==3 and event[0]==(None if start<0 else start+3),'grip confirmation')
        prev = 3
        for t in event:
            need(t is None or type(t) is int and prev<=t<=280 and digits[t-3:t]=='333','unconfirmed event')
            prev = t if t is not None else 281
    carried = all(v[2] is not None for v in events)
    return dict(flags,both_gripped=all(v[0] is not None for v in events),both_lifted=all(v[1] is not None for v in events),
                both_carried=carried,witnessed=carried and flags['strict'] and flags['supported'] and not flags['reversed_predicate'])
