"""Combine two optical estimates without retrying, overwriting or silently adding a missing skill."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import re

from gate175 import GOALS, HERE, ROOMS, SPLITS, encode, need, pc, raw, read, save, sha, trial
from skill175 import GATE, PIN, SCRIPTS, TOOL, failures, isolated, tag, validate, verify

THIN = SCRIPTS/'vla_diag_atlas_thin_tool.py'
BLUE = '33c2d0d33313d1289cda5c6b45817d05fbca65c7c240f982fa91983bf35528fa'
COMBINED = sha(encode([PIN,BLUE]))
DEV = 'e89832b6bdd9e79537e38109c1eeff5ba293e702de44b52272c7b13d0d09210a'
POLICY = 'rua-tray-delegated-osc-f32-140-240-280-v1'


def roster():
    need(sha(raw(THIN))==BLUE and sha(raw(TOOL))==PIN and pc.N==280 and pc.PREFIX==140,'program changed')
    rows,keys = [],set()
    for split,ids in SPLITS.items():
        for room in ROOMS:
            for i in ids:
                for goal in GOALS:
                    t = trial(room,i,goal)
                    def key(pin):
                        return t.key(policy=POLICY,adapter=pin,budget=280,reset_seed=0)
                    primary = key(PIN)
                    added = key(COMBINED) if goal[0]=='b' else None
                    keys.update(k for k in (primary,added) if k)
                    rows.append(dict(slot=len(rows),room=room,init=i,goal=goal,split=split,primary=primary,added=added))
    need(len(rows)==40 and len(keys)==60,'duplicate control')
    return dict(policy=POLICY,gate=GATE,primary=PIN,auxiliary=BLUE,rows=rows)


def locked():
    plan = read(HERE/'plan.json')
    need(encode(plan)==encode(roster()),'control plan changed')
    return plan


def requires(missing):
    return type(missing) is dict and missing.get('cream_cheese')=='blue_box'


def merge(p,extra):
    validate(p)
    result = deepcopy(p)
    need(requires(p.get('missing'))==(extra is not None),'unregistered tool request or missing response')
    if extra is not None and extra!=dict(missing='blue_box'):
        need(set(extra)=={'cream_cheese'},'not a thin-package response')
        result['found']['cream_cheese']=extra['cream_cheese']
        result['missing'].pop('cream_cheese')
    validate(result)
    return result


def decisions(split,primary,second):
    verify(split,primary)
    need(set(second)=={'panel','tool','rows'} and second['panel']==sha(encode(primary)) and
         second['tool']==BLUE,'unbound additional layer')
    jobs = [job for job in locked()['rows'] if job['split']==split]
    result = []
    for n,(original,extra) in enumerate(zip(primary['rows'],second['rows'],strict=True)):
        missing = original['missing']
        need((extra is not None)==requires(missing),'unexpected secondary call')
        if extra is not None:
            need(set(extra)=={'tag','source','detected','prediction','ns'} and extra['tag']==original['tag'] and
                 extra['source']==original['prediction'] and type(extra['detected']) is bool and
                 type(extra['ns']) is int and extra['ns']>0 and re.fullmatch('[0-9a-f]{64}',extra['prediction']) and
                 (extra['prediction']!=original['prediction'])==extra['detected'],'unbound fallback')
        augmented = missing
        if extra and extra['detected']:
            augmented = {k:v for k,v in missing.items() if k!='cream_cheese'}
        for job in jobs[n*4:n*4+4]:
            t = trial(job['room'],job['init'],job['goal'])
            blocked = failures(t,augmented)
            old = original['blocked'][t.goal]
            route = 'blocked' if blocked else ('added' if old else 'primary')
            key = job.get(route)
            need(route=='blocked' or key is not None,'invalid supplemental route')
            result.append(dict(job=job,key=key,route=route,original=old,blocked=blocked,
                               prediction=extra['prediction'] if route=='added' else original['prediction']))
    need(len(result)==len(jobs),'incomplete panel')
    return result


def counts(dec):
    return {k:sum(row['route']==k for row in dec) for k in ('primary','added','blocked')}


def additional(root,source,base,split,primary):
    locked()
    verify(split,primary)
    root.mkdir()
    rows = []
    for (room,i),row in zip(((k,j) for k in ROOMS for j in SPLITS[split]),primary['rows'],strict=True):
        name = f'{room}-{i}'
        p = read(base/(name+'.json'))
        need(sha(encode(p))==row['prediction'] and p.get('unavailable',p.get('missing'))==row['missing'] and
             row['tag']==tag(room,i),'stale estimate')
        validate(p)
        if not requires(row['missing']):
            rows.append(None)
            continue
        save(root/(name+'-lock.json'),dict(source=row['prediction'],tag=row['tag'],tool=BLUE))
        answer,elapsed = isolated(source,room,i,THIN)
        q = merge(p,json.loads(answer))
        save(root/(name+'.json'),q)
        entry = dict(tag=row['tag'],source=row['prediction'],detected='cream_cheese' in q['found'],
                     prediction=sha(encode(q)),ns=elapsed)
        save(root/(name+'-receipt.json'),entry)
        rows.append(entry)
    secondary = dict(panel=sha(encode(primary)),tool=BLUE,rows=rows)
    summary = counts(decisions(split,primary,secondary))
    save(root/'additional.json',secondary)
    print(summary)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--freeze',action='store_true')
    group.add_argument('--dev',type=Path)
    parser.add_argument('--source',type=Path)
    parser.add_argument('--base',type=Path)
    a = parser.parse_args()
    if a.freeze:
        save(HERE/'plan.json',roster())
        print('PLAN',sha(encode(locked())))
    else:
        additional(a.dev.resolve(),a.source.resolve(strict=True),a.base.resolve(strict=True),
                   'dev',read(HERE/'dev_vision.json',DEV))
