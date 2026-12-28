"""AT06b: check a frozen clean roster, then separate task breadth from within-episode recovery."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import re
from statistics import mean

import vla_diag_atlas as bank
from vla_diag_atlas_session import Trial, ATOMS
from vla_diag_atlas_metrics import VERSION as PROCESS, need

VERSION = 'atlas-task-breadth-v1'


def digest(x):
    return bank.sha(bank.canonical(x))


def valid_hash(x):
    return type(x) is str and bool(re.fullmatch('[a-f0-9]{64}',x))


def item(scene_id, init, goal, handover):
    need(goal in bank.ASSIGNMENTS and scene_id in bank.SCENES and valid_hash(handover),'invalid scene, goal or state digest')
    m = bank.SCENES[scene_id].compile(init,goal)[0]
    return dict(scene_id=scene_id,init=init,goal=goal,handover=handover,
                request_id=m['request_id'],task=m['scene_task_id'],semantic=m['semantic_id'])


def coverage(n,r,k):
    """Uniform without replacement among observed starts. Never estimates stochastic repeats."""
    need(all(type(v) is int for v in (n,r,k)) and 0<=r<=n and k>=1, 'invalid coverage argument')
    return 1-math.comb(n-r,k)/math.comb(n,k) if n>=k else None


def average(xs):
    return mean(xs) if xs else None


def rate(xs):
    return dict(n=len(xs),yes=sum(xs),rate=average(xs))


def panel(counts):
    result=[]
    for k in range(1,6):
        scores=[coverage(n,r,k) for n,r in counts if n>=k]
        result.append(dict(k=k,tasks=len(scores),any_strict=average(scores)))
    return result


def index(plan, pin):
    need(set(plan)=={'schema','layer','budget','items'} and plan['schema']==VERSION and digest(plan)==pin,
         'expected a pinned clean roster')
    need(type(plan['budget']) is int and plan['budget']>=20 and plan['items'] and
         re.fullmatch('[a-zA-Z0-9_-]{1,96}',plan['layer']), 'invalid layer or horizon')
    slots={}; states=set(); shared={}
    for row in plan['items']:
        sid,i,g,h=(row[k] for k in ('scene_id','init','goal','handover'))
        need(row==item(sid,i,g,h),'roster metadata mismatch')
        identity=(row['task'],h)
        need(row['request_id'] not in slots and identity not in states,'duplicate clean request or physical start')
        need(shared.setdefault((sid,i),h)==h,'inconsistent matched initial state')
        slots[row['request_id']]=row
        states.add(identity)
    return slots


def times(span, ticks):
    need(isinstance(span,dict) and type(ticks) is int and ticks>0 and span.get('ticks')==ticks,'time horizon')
    wall,sim,wait,gap=[span[x] for x in ('wall_s','sim_s','blocked_s','wall_minus_sim_s')]
    need(all(type(x) in (int,float) and math.isfinite(x) for x in (wall,sim,wait,gap))
         and wall>0 and 0<=wait<=wall and abs(sim-.05*ticks)<1e-6 and abs(wall-sim-gap)<1e-8,
         'invalid timing')
    return (wall,sim,wait,gap)


def checked_result(meta,row,budget,identity):
    trial=Trial(meta['scene_id'],meta['init'],meta['goal'])
    return checked_trial(trial,row,budget,identity)


def checked_trial(trial,row,budget,identity):
    """Verify against the caller's registered trial, not an ID derived from the submitted row."""
    need(set(row)=={'key','goal','condition','physical','online','replay','effect'} and row['condition']=='clean'
         and row['goal']==trial.goal and row['effect'] is None and row['key']==trial.key(budget=budget,**identity),
         'unexpected condition or incompatible policy')
    physical=row['physical']
    need(physical['actuation'] is None and digest(physical)==row['replay'] and
         all(valid_hash(physical[k]) for k in ('commands_sha256','states_sha256','end')), 'unverified physics')
    proc=physical['process']
    need(proc and proc['protocol']==PROCESS and proc['quality'] is not None, 'missing process readout')
    term,qual=proc['terminal'],proc['quality']
    atoms = trial.goal.split('-')
    if trial.goal not in ATOMS:
        from vla_diag_atlas_dual import audit_progress
        audit_progress(physical,trial.goal,budget)
    need(term['horizon']==budget and term['goal_maintained']==all(physical['endpoint']['predicates'][a] for a in atoms),
         'horizon or endpoint drift')
    values={k:term[k] for k in ('strict','relaxed','goal_maintained','followed','other_run3')}
    values.update({k:qual[k] for k in ('tolerant','first_pass','with_extra_close','with_regrasp','with_light_contact')})
    values.update(extra_close=proc['extra_close'],regrasp=proc['regrasp'],
                  supported=all(physical['endpoint']['supported'][a] for a in atoms))
    need(all(type(v) is bool for v in values.values()),'missing flag')
    need(not term['strict'] or (term['goal_maintained'] and term['relaxed']),'strict contradiction')
    need(not values['supported'] or term['goal_maintained'],'contact contradiction')
    need(not values['tolerant'] or term['goal_maintained'],'tolerant contradiction')
    need(not values['first_pass'] or (values['tolerant'] and values['strict'] and not
         (values['extra_close'] or values['regrasp'] or values['with_light_contact'])),'first pass contradiction')
    for flag in ('extra_close','regrasp'):
        need(values['with_'+flag]==(values['tolerant'] and values[flag]),'retry contradiction')
    first=term['strict_first']
    need(first is None or (type(first) is int and 10<=first<=budget),'invalid time of completion')
    need(not term['strict'] or first is not None,'missing strict window')
    need(term['followed']==(first is not None and first+20<=budget),'follow-up opportunity')
    need(type(term['strict20']) is bool if term['followed'] else term['strict20'] is None,'invalid strict20')
    need(term['endpoint_strict_loss'] is ((not term['strict']) if first is not None else None),'loss denominator')
    clock=row['online']['clock']
    full=times(clock['full'],budget)
    prefix=None
    if first is None:
        need(clock['first_strict'] is None,'invented completion time')
    else:
        prefix=times(clock['first_strict'],first)
        need(all(a<=b+1e-8 for a,b in zip(prefix[:3],full[:3])), 'time prefix exceeds horizon')
    return dict(**values,strict20=term['strict20'],lost_by_end=term['endpoint_strict_loss'],full=full,first=prefix)


def summarize_time(spans):
    keys=('wall_s','sim_s','blocked_s','wall_minus_sim_s')
    # Archived AT08s used left-to-right addition before Python 3.12 changed sum(float).
    totals = [0.0] * len(keys)
    for span in spans:
        for i in range(len(keys)):
            totals[i] += span[i]
    return dict(n=len(spans),**{k:totals[j] if spans else None for j,k in enumerate(keys)})


def score(plan,pin,data,*,revision_identity_sha256=None):
    """A Hub revision requires a separate trusted commitment, never a digest from the submitted result."""
    roster=index(plan,pin)
    need(set(data)=={'plan_sha256','identity','rows'} and data['plan_sha256']==pin,'wrong result header')
    identity=data['identity']
    need(set(identity)=={'policy','adapter','reset_seed'} and valid_hash(identity['adapter']) and
         type(identity['reset_seed']) is int, 'model identity')
    if revision_identity_sha256 is None:
        need(valid_hash(identity['policy']),'model identity')
    else:
        need(valid_hash(revision_identity_sha256) and type(identity['policy']) is str and
             re.fullmatch('[0-9a-f]{40}',identity['policy']) and digest(identity)==revision_identity_sha256,
             'uncommitted policy revision')
    results={}
    for envelope in data['rows']:
        rid=envelope['request_id']
        need(set(envelope)=={'request_id','handover','result'} and rid in roster and rid not in results and
             envelope['handover']==roster[rid]['handover'], 'inconsistent measurement')
        results[rid]=checked_result(roster[rid],envelope['result'],plan['budget'],identity)
    missing=sorted(set(roster)-set(results))
    status=dict(schema=VERSION,layer=plan['layer'],plan_sha256=pin,identity=identity,
                expected=len(roster),measured=len(results),missing=missing)
    if missing:
        return dict(**status,complete=False,scores=None)
    tasks=defaultdict(list)
    for rid,meta in roster.items():
        tasks[meta['task']].append(rid)
    counts={task:(len(ids),sum(results[r]['strict'] for r in ids)) for task,ids in tasks.items()}
    macros={}
    for grouping in ('scene_id','semantic'):
        grouped=defaultdict(list)
        for task,(n,r) in counts.items():
            grouped[roster[tasks[task][0]][grouping]].append(r/n)
        macros[grouping]=dict(groups=len(grouped),strict=mean(mean(values) for values in grouped.values()))
    hist=Counter(f'{r}/{n}' for n,r in counts.values())
    complete_five=[v for v in counts.values() if v[0]==5]
    measured=list(results.values())
    rates={k:rate([o[k] for o in measured if o[k] is not None]) for k in measured[0] if k not in ('full','first')}
    card=dict(tasks=len(counts),strict_task_macro=mean(r/n for n,r in counts.values()),group_macro=macros,
              task_histogram=hist,any_start=rate([r>0 for n,r in counts.values()]),
              every_start=rate([r==n for n,r in counts.values()]),
              coverage_by_available=panel(counts.values()),coverage_complete_five=panel(complete_five),
              per_task={k:dict(n=n,strict=r) for k,(n,r) in counts.items()},episode_rates=rates,
              full=summarize_time([o['full'] for o in measured]),
              first_strict=summarize_time([o['first'] for o in measured if o['first'] is not None]))
    if any(meta['goal'] not in ATOMS for meta in roster.values()):
        from vla_diag_atlas_dual import paired_card
        card['dual'] = paired_card(roster,{r['request_id']:r['result']['physical'] for r in data['rows']},plan['budget'])
    return dict(**status,complete=True,scores=card)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--pin',required=True,help='SHA-256 of the frozen canonical plan, not of the results')
    p.add_argument('--results',type=Path,required=True)
    args=p.parse_args()
    doc=score(json.loads(args.plan.read_bytes()),args.pin,json.loads(args.results.read_bytes()))
    print(json.dumps(doc,allow_nan=False,sort_keys=True,indent=2))
    if not doc['complete']:
        raise SystemExit(2)
