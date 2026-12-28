"""Score joint packing, including any loss of the first placement during the second segment."""
from __future__ import annotations

from math import isfinite
import re

if __package__:
    from . import vla_diag_atlas_metrics as metrics
    from . import vla_diag_atlas_pack as pack
else:
    import vla_diag_atlas_metrics as metrics
    import vla_diag_atlas_pack as pack

need = metrics.need
HORIZON = 560
ATOMS = ('ap','ar','bp','br')


def checked_columns(stream,names):
    need(type(stream) is dict and set(stream)==set(names) and
         all(type(s) is str and re.fullmatch('[0123]{560}',s) for s in stream.values()),'missing tick or illegal code')


def score(scene_id,streams):
    """The first-object test is a subgoal check, not a replacement for joint success."""
    s = pack.scene(scene_id)
    a,b,plate,receiver,spare = names = list(map(pack.bank.inst,s.objects))
    need(set(streams)=={'atoms','fingers','collateral'},'unknown evidence')
    atoms,fingers,other = (streams[k] for k in ('atoms','fingers','collateral'))
    checked_columns(atoms,ATOMS)
    checked_columns(fingers,names)
    need(set(other)=={'by_body','contact_ticks','minimal_effect'} and set(other['by_body'])=={plate,spare},
         'plate is not a permitted destination')
    n = other['contact_ticks']
    need(type(n) is int and 0<=n<=HORIZON,'invalid contact count')
    counts = []
    for k,body in other['by_body'].items():
        need(set(body)=={'max_mm','max_deg','contact_ticks','within_limits'} and
             all(type(body[v]) in (int,float) and isfinite(body[v]) and body[v]>=0 for v in ('max_mm','max_deg')),
             'invalid collateral movement')
        count = body['contact_ticks']
        need(type(count) is int and sum(x!='0' for x in fingers[k])<=count<=n and
             body['within_limits'] is (body['max_mm']<=10+1e-9 and body['max_deg']<=10+1e-9),'contact mismatch')
        counts.append(count)
    minimal = n<=2 and all(d['within_limits'] for d in other['by_body'].values())
    need(n<=sum(counts) and other['minimal_effect'] is minimal,'invalid touch union')
    masks = [{k:int(v[j]) for k,v in fingers.items() if v[j]!='0'} for j in range(HORIZON)]
    together = [x in '13' and y in '13' for x,y in zip(atoms['ar'],atoms['br'],strict=True)]
    result = metrics.score_episode_events(together,masks,primary_targets=[a,b],allowed_receivers=[receiver])
    def settled(k,obj):
        return [code=='3' and f=='0' for code,f in zip(atoms[k],fingers[obj],strict=True)]
    first,second = settled('ar',a),settled('br',b)
    initial = all(first[270:280])
    retained = all(first[-10:])
    lost_ticks = [j+1 for j in range(280,HORIZON) if not first[j]] if initial else []
    wrong = any(c in '13' for k in ('ap','bp') for c in atoms[k][-10:])
    released = not any(set(frame)&{a,b} for frame in masks[-10:])
    return dict(strict=result['strict'],tolerant=result['goal_maintained'] and released and minimal,
                followed=result['followed'],strict20=result['strict20'],other_run3=result['other_run3'],
                settled_at_280=initial,settled_first_end=retained,settled_second_end=all(second[-10:]),
                first_loss_tick=lost_ticks[0] if lost_ticks else None,loss_ticks=len(lost_ticks) if initial else None,
                wrong_plate=wrong,both_supported_released=retained and all(second[-10:]),
                retained=retained if initial else None)


def witness(scene_id,streams,events):
    """Additional order-specific witness gate; never impose this order on a policy."""
    s = pack.scene(scene_id)
    need(type(events) is list and len(events)==2,'need two segment records')
    for index,(name,vector) in enumerate(zip((s.a,s.b),events,strict=True)):
        need(type(vector) is list and len(vector)==3,'bad event vector')
        digits = streams['fingers'][pack.bank.inst(name)][280*index:280*(index+1)]
        pos = digits.find('333')
        need(vector[0]==(None if pos<0 else pos+3),'wrong grip tick')
        prev = 3
        for tick in vector:
            need(tick is None or (type(tick) is int and prev<=tick<=280 and digits[tick-3:tick]=='333'),
                 'transport outside a stable grasp')
            prev = tick if tick is not None else 281
    flags = score(scene_id,streams)
    carried = all(v[2] is not None for v in events)
    return dict(flags,both_gripped=all(v[0] is not None for v in events),both_lifted=all(v[1] is not None for v in events),
                both_carried=carried,witnessed=carried and flags['strict'] and
                flags['both_supported_released'] and not flags['wrong_plate'])
