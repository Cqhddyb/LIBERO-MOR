"""Offline, same-route comparisons of action precision. No agency, model or real-time claims."""
from __future__ import annotations

import argparse
from collections import defaultdict
import gzip
import json
import math
from pathlib import Path
import re

import numpy as np

import exam142 as run
from exam142 import HERE, SCALES, b, encode, live, need, sha, skill

PINS = {'f32':'c8cb71ff580ebac8f677bb9f48677ce2a0561a28e9b341d82d3bb15a94d775dc',
        'q127':'59e047f1ee0ab6254a880b8d2b44f19f3849ab60b0cd436ecc7eeb7dc1d9b255',
        'q7':'47452c3b2169f39b721e99cc143cb0c08c8c0f2d079e7c7f31b3894c6b9cb8aa'}
ARMS = ('q127','q7')


def pilots():
    groups = {}
    for m,pin in PINS.items():
        filename = 'calibration.json' if m=='f32' else m+'-pilot.json'
        rows = skill.read(HERE/filename,pin)
        need(run.check_group(0,m,rows)==pin,'changed pilot')
        groups[m] = rows
    return groups


def events(i,p):
    job = b.reference()[0][i]
    target,receiver = map(live.bank.inst,skill.SCENE.assignments(job['route'])[0])
    proc = p['process']
    term,collateral = proc['terminal'],proc['collateral']
    contacts = term['terminal_contact_steps']
    by = collateral['by_body']
    need(set(by)==set(map(live.bank.inst,skill.SCENE.objects))-{target,receiver} and
         all(v['within_limits']==(v['max_mm']<=10+1e-9 and v['max_deg']<=10+1e-9) for v in by.values()),
         'wrong bystander or effect')
    minimal = collateral['contact_ticks']<=2 and all(v['within_limits'] for v in by.values())
    released = target not in contacts
    need(minimal==collateral['minimal_effect'] and released==proc['targets_released'],'release or effect drift')
    strict = term['goal_maintained'] and not contacts
    tolerant = term['goal_maintained'] and released and minimal
    need(term['strict'] is strict and proc['quality']['tolerant'] is tolerant and
         (not term['other_run3'] or term['other_steps']>=3),'inconsistent contact scoring')
    grips = proc['stable_grips'][target]
    need((grips[0] if grips else None)==term['grasp_first'] and term['horizon']==280 and
         all(3<=v<=280 for v in grips),'invalid grasp receipt')
    for k in ('requested','applied','states'):
        need(re.fullmatch('[0-9a-f]{64}',p[k]),'unbound physical evidence')
    return dict(strict=strict,tolerant=tolerant,grasp=bool(grips),held_at_return=p['mask']==3,
                other_run3=term['other_run3'],minimal_effect=minimal)


def changes(pairs):
    pairs = list(pairs)
    need(all(type(a) is bool and type(b) is bool for a,b in pairs),'unverified event')
    return dict(n=len(pairs),before=sum(a for a,b in pairs),after=sum(b for a,b in pairs),
                lost=sum(a and not b for a,b in pairs),gained=sum(b and not a for a,b in pairs))


def condition(i):
    job = b.reference()[0][i]
    return ('blocked' if job['fault'] else 'normal')+'_'+job['suffix'].lower()


def split(indices,observations,executions):
    jobs = b.reference()[0]
    events_by_arm = {m:{i:events(i,observations[m][i]) for i in indices} for m in SCALES}
    def measures(ids):
        return {m:{field:changes((events_by_arm['f32'][i][field],events_by_arm[m][i][field]) for i in ids)
                   for field in events_by_arm[m][ids[0]]} for m in ARMS}
    per_condition = defaultdict(list)
    for i in indices:
        per_condition[condition(i)].append(i)
    need(len(per_condition)==4 and all(len(v)*4==len(indices) for v in per_condition.values()),'unbalanced menu')
    modes = {}
    for m in ARMS:
        rows = [executions[m][i] for i in indices]
        errs = [r['residual'] for r in rows]
        ticks = 280*len(rows)
        modes[m] = dict(ticks=ticks,changed_ticks=sum(r['changed_ticks'] for r in errs),
            changed_values=sum(r['changed_values'] for r in errs),motion_values=ticks*6,
            max_abs=max(r['max_abs'] for r in errs),rmse=math.sqrt(math.fsum(r['squared'] for r in errs)/(ticks*6)),
            servo_differs_from_continuous=sum(executions[m][i]['servo']!=observations['f32'][i]['requested'] for i in indices),
            state_stream_changed=sum(observations[m][i]['states']!=observations['f32'][i]['states'] for i in indices),
            grants=sum(len(r['grants']) for r in rows),actionable_returns=sum(e['can_act'] for r in rows for e in r['grants']))
    # The two tails share one hand-back. Never count that opportunity twice.
    held = {}
    for m in SCALES:
        prior = {}
        for i in indices:
            j,p = jobs[i],observations[m][i]
            key = j['init'],j['route'],j['fault']
            value = p['prefixes']['240'],p['mask'],p['held'],p['openings'][2]
            need(prior.setdefault(key,value)==value,'terminal decision changed a prior observation')
        need(2*len(prior)==len(indices),'missing hand-back')
        held[m] = {side:sum(v[1]==3 for k,v in prior.items() if k[2]==fault)
                   for side,fault in [('normal',False),('blocked',True)]}
    return dict(paths=len(indices),routes=len(indices)//4,terminal=measures(indices),
                by_condition={k:measures(v) for k,v in per_condition.items()},
                target_held_once_per_route_and_condition=held,transport=modes)


def summary(rest):
    control = pilots()
    need(set(rest)==set(ARMS) and all(len(batches)==19 for batches in rest.values()),'incomplete comparisons')
    runs = {}
    reference = [run.original(i) for i in range(80)]
    observed = {'f32':reference}
    for mode in ARMS:
        rows = list(control[mode])
        for g,part in enumerate(rest[mode],1):
            run.check_group(g,mode,part)
            rows.extend(part)
        need(len(rows)==80 and len({r['label']['key'] for r in rows})==80,'duplicate result')
        runs[mode] = rows
        observed[mode] = [r['physical'] for r in rows]
    return dict(version=run.VERSION,reference=b.LEDGER,calibration_and_pilots=PINS,
                ledger=sha(encode(rest)+b'\n'),new_agent_calls=0,continuous_reused=80,
                calibration_replays=4,precision_replays=sum(map(len,runs.values())),
                dev=split(range(16),observed,runs),transfer=split(range(16,80),observed,runs))


def export(root):
    names = ['f32-0']+[f'{m}-{g}' for m in ARMS for g in range(20)]
    need({p.stem for p in root.glob('*.json')}==set(names),'incomplete or unexpected groups')
    for mode,rows in pilots().items():
        need(encode(rows)==encode(skill.read(root/f'{mode}-0.json')),'wrong pilot file')
    rest = {m:[skill.read(root/f'{m}-{g}.json') for g in range(1,20)] for m in ARMS}
    card = summary(rest)
    raw = encode(rest)+b'\n'
    need(not any(x in raw for x in (b'/home/',b'/data/',b'http:',b'https:',b'\\',b'GPU-')),'unpublishable path')
    with (HERE/'groups.json.gz').open('xb') as f:
        f.write(gzip.compress(raw,mtime=0))
    live.save(HERE/'card.json',card)


def check():
    raw = gzip.decompress((HERE/'groups.json.gz').read_bytes())
    result = summary(json.loads(raw))
    need(sha(raw)==result['ledger'] and encode(result)+b'\n'==skill.raw(HERE/'card.json'),'summary mismatch')
    return result


def verify_streams(job,row,mode,raw,wire):
    need(raw.shape==(280,7) and run.command_hash(raw)==row['servo'] and
         run.command_hash(wire)==row['physical']['requested'] and
         run.residual(raw,wire,mode)==row['residual'],'unmatched servo request or transport')
    executed = np.stack([live.actuate(u,tick,job['fault']) for tick,u in enumerate(wire,1)])
    expected = row['physical']
    need(run.command_hash(executed)==expected['applied'] and
         (np.flatnonzero(np.any(wire!=executed,axis=1))+1).tolist()==expected['changed'] and
         all(run.command_hash(executed[:int(t)])==v[0] for t,v in expected['prefixes'].items()),
         'post-transport intervention drift')


def verify_run(root):
    """Check private raw command streams without executing a simulator or policy."""
    jobs = b.reference()[0]
    expected = {'f32-0'}|{f'{m}-{g}' for m in ARMS for g in range(20)}
    need({p.name for p in root.iterdir()}==expected,'foreign or missing group')
    rest = {m:[] for m in ARMS}
    for m in SCALES:
        for g in range(1 if m=='f32' else 20):
            group = root/f'{m}-{g}'
            rows = skill.read(group/'group.json')
            digest = run.check_group(g,m,rows)
            if g==0:
                need(digest==PINS[m],'different calibration or pilot')
            else:
                rest[m].append(rows)
            for i,row in enumerate(rows,4*g):
                folder = group/str(i)
                need(skill.read(folder/'lock.json')==row['label'] and skill.read(folder/'receipt.json')==row and
                     skill.read(folder/'replay.json')==row['replay'] and skill.read(folder/'primary.json')==
                     {k:v for k,v in row.items() if k not in ('label','replay')},'missing primary or replay')
                raw,wire = (np.load(folder/name,allow_pickle=False) for name in ('servo.npy','wire.npy'))
                verify_streams(jobs[i],row,m,raw,wire)
    report = summary(rest)
    need(encode(report)==encode(check()),'private streams do not match the public run')
    return report


def display(c):
    print('142 | fixed skills; no agent calls | transfer branches',c['transfer']['paths'])
    for mode,r in c['transfer']['terminal'].items():
        print(mode,'| strict',r['strict'],'| tolerant',r['tolerant'],'| other_run3',r['other_run3'])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    action = ap.add_mutually_exclusive_group()
    action.add_argument('--export',type=Path)
    action.add_argument('--verify-run',type=Path)
    a = ap.parse_args()
    if a.export:
        export(a.export)
    display(verify_run(a.verify_run) if a.verify_run else check())
