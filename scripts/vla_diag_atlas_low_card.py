"""Summaries over separately verified Atlas low-workspace trials. No simulation or model access."""
from __future__ import annotations

from collections import Counter,defaultdict

from vla_diag_atlas_low_session import LowTrial, breadth, components, need

MEASURES = ('strict','tolerant','first_pass','local')
SURFACES = ('coffee_table','floor')
OUTCOMES = ('absent','requested','other_object','other_receiver','other_both','multiple')
STAGES = ('no_target_touch','touch_no_grasp','grasp_no_strict','strict_then_lost','strict')


def placement(goal, supported):
    """One supported placement is not necessarily the one requested. Never force a multi-label tie."""
    need(goal in components.ATOMS and set(supported)==set(components.ATOMS) and
         all(type(v) is bool for v in supported.values()), 'full single-goal contact window required')
    observed = [k for k,v in supported.items() if v]
    if not observed:
        return 'absent'
    if len(observed)>1:
        return 'multiple'
    k = observed[0]
    if k==goal:
        return 'requested'
    if k[1]==goal[1]:
        return 'other_object'
    return 'other_receiver' if k[0]==goal[0] else 'other_both'


def phase(flags):
    # Descriptive precedence, not a claim that every completion required a grasp.
    if flags['strict']:
        return 'strict'
    if flags['ever_strict']:
        return 'strict_then_lost'
    if flags['grasp']:
        return 'grasp_no_strict'
    return 'touch_no_grasp' if flags['touch'] else 'no_target_touch'


def four_way(pairs):
    out = dict(both=0,left_only=0,right_only=0,neither=0)
    for a,b in pairs:
        need(type(a) is type(b) is bool, 'unverified opportunity')
        out['both' if a and b else 'left_only' if a else 'right_only' if b else 'neither'] += 1
    return dict(n=sum(out.values()),**out)


def frequencies(labels, values):
    c = Counter(values)
    need(set(c)<=set(labels), 'unknown category')
    return {k:c[k] for k in labels}


def coverage(trials):
    return dict(requests=len(trials),starts=len({(t.scene_id,t.init) for t in trials}),
                workspaces=len({t.scene.arena for t in trials}),graphs=len({t.scene_id for t in trials}),
                scene_tasks=len({(t.scene_id,t.goal) for t in trials}),
                semantics=len({t.scene.detail(t.goal)['semantic_id'] for t in trials}))


def summary(items, *, single, horizon):
    trials = list(items)
    values = [v for v,_ in items.values()]
    n = len(trials)
    budget = 280 if single else 560
    fields = ('strict','tolerant','first_pass','with_extra_close','with_regrasp','with_light_contact',
              'other_run3','touch','grasp','goal_maintained','supported','local','ever_strict','followed',
              'strict20','lost_by_end','extra_close','regrasp','minimal_collateral')
    rates = {k:breadth.rate([v[k] for v in values if v[k] is not None]) for k in fields}
    need(rates['strict20']['n']==rates['followed']['yes'] and
         rates['ever_strict']['yes']==rates['lost_by_end']['n']==rates['strict']['yes']+rates['lost_by_end']['yes'],
         'follow-up opportunities changed')
    calls = sum(len(r['online']['query_ticks']) for _,r in items.values())
    need(calls==n*len(range(1,budget+1,horizon)) and all(t.budget==budget for t in trials),'unpaired cadence')
    success = [t for t,(v,_) in items.items() if v['strict']]
    out = dict(n=n,steps=budget*n,calls=calls,coverage=coverage(trials),strict_coverage=coverage(success),events=rates,
               stages=frequencies(STAGES,map(phase,values)),
               strict_vs_tolerant=four_way((v['strict'],v['tolerant']) for v in values),
               full=breadth.summarize_time([v['full'] for v in values]),
               until_first_strict=breadth.summarize_time([v['first'] for v in values if v['first'] is not None]))
    if single:
        out['placement'] = frequencies(OUTCOMES,(placement(t.goal,r['physical']['endpoint']['supported'])
                                                for t,(_,r) in items.items()))
    else:
        out['targets_final_local'] = [sum(v['progress']['final_local']==k for v in values) for k in range(3)]
        out['any_local_ever'] = sum(v['progress']['any_local'] for v in values)
    return out


def paired(items):
    """Matched request, not matched images: geometry and both cameras may change across rooms."""
    by_key = defaultdict(dict)
    for t,(flags,_) in items.items():
        s = t.scene
        key = (s.a,s.b,s.receiver,t.init,t.goal)
        need(s.arena not in by_key[key], 'duplicate trial')
        by_key[key][s.arena] = flags
    pairs = [(b[SURFACES[0]],b[SURFACES[1]]) for b in by_key.values() if set(b)==set(SURFACES)]
    return dict(units=len(by_key),incomplete=len(by_key)-len(pairs),
                **{k:four_way((a[k],b[k]) for a,b in pairs) for k in MEASURES})


def composition(items):
    triples = []
    missing = 0
    for t,(joint,_) in items.items():
        if t.goal in components.GOALS:
            a,b = [LowTrial(t.scene_id,t.init,k) for k in t.goal.split('-')]
            if a in items and b in items:
                triples.append((items[a][0],items[b][0],joint))
            else:
                missing += 1
    return dict(incomplete=missing,**{k:four_way((a[k] and b[k],j[k]) for a,b,j in triples)
                                   for k in ('strict','tolerant','local')})


def score(items, horizon, pilot_objects):
    """Input is keyed by actual registered trials. Include only independently verified rows."""
    need(items and all(type(t) is LowTrial for t in items), 'missing low panel')
    out = dict(coverage=coverage(list(items)),composition=composition(items))
    for name,single in (('single',True),('dual',False)):
        data = {t:x for t,x in items.items() if (t.goal in components.ATOMS)==single}
        def report(rows):
            return summary(rows,single=single,horizon=horizon)
        cells = {room+'--'+dest:report({t:x for t,x in data.items() if (t.scene.arena,t.scene.receiver)==(room,dest)})
                 for room in SURFACES for dest in ('basket','wooden_tray')}
        out[name] = dict(all=report(data),cells=cells,coffee_to_floor=paired(data),
                         pairs_by_receiver={r:paired({t:x for t,x in data.items() if t.scene.receiver==r})
                                            for r in ('basket','wooden_tray')})
        if single:
            clean = {t:x for t,x in data.items() if (t.scene.a,t.scene.b)!=pilot_objects}
            out[name]['placement_without_pilot_objects'] = dict(n=len(clean),counts=report(clean)['placement'])
    return out
