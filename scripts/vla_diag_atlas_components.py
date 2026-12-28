"""Compare four independent Atlas skills with both simultaneous assignments, without rerunning a policy."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re

import vla_diag_atlas as bank
from vla_diag_atlas_breadth import Trial, checked_result, digest, item, need, valid_hash
from vla_diag_atlas_dual import ATOMS, GOALS, audit_progress, rate, terminal_readout

VERSION = 'atlas-components-v1'
SINGLE = 280
DUAL = 560
MEASURES = ('strict','tolerant','local')
LAYERS = ('matched','different','unknown')


def index(plan, pin):
    """The pin must come from the registration, not the results file."""
    need(set(plan)=={'schema','identity','horizon','starts'} and plan['schema']==VERSION and
         digest(plan)==pin and type(plan['starts']) is list and plan['starts'], 'unbound plan')
    model = plan['identity']
    need(set(model)=={'policy','adapter','reset_seed'} and valid_hash(model['adapter']) and
         type(model['policy']) is str and re.fullmatch('[0-9a-f]{40}([0-9a-f]{24})?',model['policy']) and
         type(model['reset_seed']) is int and type(plan['horizon']) is int and 1<=plan['horizon']<=SINGLE,
         'invalid policy identity or execution chunk')
    tasks, states = {}, set()
    for start in plan['starts']:
        scene, i = start['scene'],start['init']
        need(set(start)=={'scene','init','trace','handover','rgb','profiles'} and scene in bank.SCENES and
             type(i) is int and 0<=i<len(bank.LAYOUTS) and set(start['profiles'])==set(bank.ASSIGNMENTS) and
             all(x is None or valid_hash(x) for x in start['profiles'].values()), 'invalid start or response layer')
        need(set(start['rgb'])=={'agentview','robot0_eye_in_hand'} and
             all(valid_hash(x) for x in (start['trace'],start['handover'],*start['rgb'].values())), 'missing reset evidence')
        state = scene,start['handover']
        need(state not in states,'same physical state reused')
        states.add(state)
        for goal in bank.ASSIGNMENTS:
            trial = Trial(scene,i,goal)
            budget = SINGLE if goal in ATOMS else DUAL
            key = trial.key(budget=budget,**model)
            need(key not in tasks, 'duplicate request')
            proof = dict(trace=start['trace'],handover=start['handover'],rgb=start['rgb'],profile=start['profiles'][goal])
            tasks[key] = trial,budget,proof
    return tasks


def events(trial, result):
    """Rebuild global outcome flags. The list of bystanders depends on the instruction."""
    return _events(trial,result,SINGLE if trial.goal in ATOMS else DUAL)


def reoffer_events(trial,result):
    """Separate continuation track only. Never infer a native single trial's budget from a receipt."""
    need(trial.goal in ATOMS and trial.condition=='clean' and
         result['physical']['process']['terminal']['horizon']==2*SINGLE,'wrong continuation horizon or request')
    return _events(trial,result,2*SINGLE)


def _events(trial,result,budget):
    proc = result['physical']['process']
    term, collateral = proc['terminal'], proc['collateral']
    pairs = trial.scene.assignments(trial.goal)
    targets, receivers = ({bank.inst(pair[i]) for pair in pairs} for i in (0,1))
    others = set(map(bank.inst,trial.scene.objects)) - targets - receivers
    bodies = collateral['by_body']
    need(others == set(bodies), 'incomplete bystander set')
    ticks = collateral['contact_ticks']
    need(type(ticks) is int and 0<=ticks<=budget, 'invalid contact ticks')
    for body in bodies.values():
        mm, deg, n = (body[k] for k in ('max_mm','max_deg','contact_ticks'))
        need(all(type(a) in (int,float) and math.isfinite(a) and a>=0 for a in (mm,deg)) and
             deg<=180 and type(n) is int and 0<=n<=ticks and
             body['within_limits'] is (mm<=10+1e-9 and deg<=10+1e-9), 'invalid bystander impact')
    minimal = ticks<=2 and all(v['within_limits'] for v in bodies.values())
    need(ticks<=sum(v['contact_ticks'] for v in bodies.values()) and
         collateral['minimal_effect'] is minimal and type(term['other_steps']) is int and
         0<=term['other_steps']<=ticks and (not term['other_run3'] or term['other_steps']>=3),
         'inconsistent collision report')
    contact = term['terminal_contact_steps']
    need(set(contact)<=targets|receivers|others and all(type(n) is int and 1<=n<=10 for n in contact.values()),
         'invalid last-window contacts')
    goal = term['goal_maintained']
    released = targets.isdisjoint(contact)
    strict = goal and not contact
    need(term['strict'] is strict and term['relaxed'] is (goal and set(contact)<=receivers) and
         proc['targets_released'] is released, 'terminal mismatch')
    closes, grips = proc['close_segments'],proc['stable_grips']
    need(set(grips)==targets,'unregistered target')
    for starts in (closes,*grips.values()):
        need(all(type(i) is int and 3<=i<=budget for i in starts) and
             all(b-a>=6 for a,b in zip(starts,starts[1:])), 'impossible segment')
    # A bilateral streak can move to another target without ending the global streak.
    first_grip = min((i for seq in grips.values() for i in seq),default=None)
    grasp = term['grasp_first']
    need((grasp is None or type(grasp) is int and 3<=grasp<=budget) and
         (grasp==first_grip if len(targets)==1 else first_grip is None or grasp is not None and grasp<=first_grip),
         'grasp drift')
    extra, retry = len(closes)>len(targets),any(len(g)>1 for g in grips.values())
    tolerant = goal and released and minimal
    brush = minimal and ticks>0
    first = (tolerant and strict and not brush and len(closes)==len(targets) and
             all(len(g)==1 for g in grips.values()))
    quality = dict(tolerant=tolerant,first_pass=first,non_first_pass=tolerant and not first,
                   with_extra_close=tolerant and extra,with_regrasp=tolerant and retry,
                   with_light_contact=tolerant and brush,
                   other_non_first=tolerant and not (first or extra or retry or brush))
    need(proc['extra_close'] is extra and proc['regrasp'] is retry and
         bank.canonical(proc['quality'])==bank.canonical(quality), 'retry or quality mismatch')
    return dict(touch=term['touch_first'] is not None,grasp=grasp is not None,ever_strict=term['strict_first'] is not None,
                minimal_collateral=minimal,**quality)


def validate(trial, budget, proof, row, plan):
    meta = item(trial.scene_id,trial.init,trial.goal,proof['handover'])
    flags = checked_result(meta,row,budget,plan['identity'])
    return validate_events(trial,budget,row,plan['horizon'],flags)


def validate_events(trial, budget, row, horizon, flags):
    """Add the same process, timing and support checks to an already verified receipt."""
    flags = dict(flags,**events(trial,row))
    online = row['online']
    clock = online['clock']['full']
    ticks = list(range(1,budget+1,horizon))
    need(online['changed_queries']==online['changed_frames']==[] and online['query_ticks']==ticks and
         clock['complete_calls']==len(ticks) and clock['inflight_calls']==0 and
         0<clock['blocked_s']==clock['request_sum_s']==clock['request_union_s'], 'not a clean lockstep episode')
    physical = row['physical']
    endpoint = physical['endpoint']
    if budget==SINGLE:
        codes = endpoint['window']
        need('dual' not in physical and len(codes)==4 and all(re.fullmatch('[0-3]{10}',s) for s in codes),
             'incomplete single-goal endpoint')
        window = [[int(col[t]) for col in codes] for t in range(10)]
        need(bank.canonical(endpoint)==bank.canonical(terminal_readout(window,None)), 'endpoint drift')
        # Identical local criterion to code 3 on the dual trace, even if a *different* object is touched.
        flags['local'] = flags['supported'] and physical['process']['targets_released']
    else:
        progress = audit_progress(physical,trial.goal,budget)
        contacts = physical['process']['terminal']['terminal_contact_steps']
        for atom,(target,_) in zip(trial.goal.split('-'),trial.scene.assignments(trial.goal),strict=True):
            raw = physical['dual']['atoms'][atom]
            need(sum(bool(int(c)&4) for c in raw[-10:])==contacts.get(bank.inst(target),0),'local release drift')
        flags.update(progress=progress,local=progress['final_local']==2)
    return flags


def layer(profiles):
    need(len(profiles)==3 and all(h is None or valid_hash(h) for h in profiles),'invalid response triple')
    return 'unknown' if None in profiles else ('matched' if len(set(profiles))==1 else 'different')


def compare(scene,i,goal,values,profiles):
    atoms = goal.split('-')
    a,b = atoms
    joint = values[goal]
    progress = joint['progress']
    return dict(scene=scene,init=i,workspace=bank.SCENES[scene].arena,goal=goal,
                layer=layer([profiles[k] for k in (a,b,goal)]),
                singles={k:[values[g][k] for g in atoms] for k in MEASURES},
                joint={k:joint[k] for k in MEASURES},
                retained=[progress['terminal'][g] for g in atoms],
                ever_separate_only=progress['separate_only'],ever_joint=progress['joint_local'])


def summarize(rows):
    """Rows are sentences, not independent starts. Return null rates for empty opportunities."""
    groups = {}
    for key in MEASURES:
        strata = []
        for count in range(3):
            group = [row for row in rows if sum(row['singles'][key])==count]
            hist = Counter(sum(row['retained']) for row in group)
            strata.append(dict(single_passes=count,joint_pass=rate(row['joint'][key] for row in group),
                               retained_local=[hist[i] for i in range(3)]))
        groups[key] = strata
    pairs = Counter((x,y) for row in rows for x,y in zip(row['singles']['local'],row['retained'],strict=True))
    need(sum(pairs.values())==2*len(rows),'wrong number of components')
    return dict(starts=len({(r['scene'],r['init']) for r in rows}),sentences=len(rows),strata=groups,
                local=dict(both=pairs[True,True],only_single=pairs[True,False],only_joint=pairs[False,True],
                           neither=pairs[False,False]),
                ever_separate_only=rate(r['ever_separate_only'] for r in rows),ever_joint=rate(r['ever_joint'] for r in rows))


def strata(rows):
    return {k:summarize([r for r in rows if r['layer']==k]) for k in LAYERS}


def score(plan,pin,data):
    tasks = index(plan,pin)
    need(set(data)=={'plan_sha256','rows'} and data['plan_sha256']==pin and type(data['rows']) is list,
         'wrong result header')
    seen, values = set(), {}
    for entry in data['rows']:
        row = entry['result']
        key = row['key']
        need(set(entry)=={'proof','result'} and key in tasks and key not in seen,'duplicate or unknown request')
        trial,budget,proof = tasks[key]
        need(bank.canonical(entry['proof'])==bank.canonical(proof),'reset, cameras or response mismatch')
        seen.add(key)
        values.setdefault((trial.scene_id,trial.init),{})[trial.goal] = validate(trial,budget,proof,row,plan)
    missing = sorted(tasks.keys()-seen)
    status = dict(schema=VERSION,plan_sha256=pin,expected=len(tasks),measured=len(seen),missing=missing,
                  complete=not missing,scores=None)
    if missing:
        return status
    rows = []
    for start in plan['starts']:
        scene,i = start['scene'],start['init']
        for goal in GOALS:
            rows.append(compare(scene,i,goal,values[scene,i],start['profiles']))
    status['scores'] = dict(by_layer=strata(rows),by_workspace={k:strata([r for r in rows if r['workspace']==k])
                             for k in sorted({r['workspace'] for r in rows})},sentences=rows)
    return status


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--plan',required=True,type=Path)
    ap.add_argument('--pin',required=True,help='trusted canonical plan SHA-256')
    ap.add_argument('--results',required=True,type=Path)
    args = ap.parse_args()
    card = score(json.loads(args.plan.read_bytes()),args.pin,json.loads(args.results.read_bytes()))
    print(json.dumps(card,sort_keys=True,indent=2,allow_nan=False))
    if not card['complete']:
        raise SystemExit(2)
