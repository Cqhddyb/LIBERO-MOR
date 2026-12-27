"""Register the complement of 121, not an opportunity to retry a rejected graph."""
from __future__ import annotations

import argparse
from contextlib import nullcontext
from functools import lru_cache
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-172-atlas-component-controls'))
import plan172 as previous
import gate121 as source
from gate121 import GOALS, admission, bank, base, configure, need, prior, read, encode, save, sha, verify_assets

VERSION = 'atlas-complement-handover-177-v1'


def schedule():
    other,proof = previous.reference()
    singles,_,single_pin = previous.locked()
    legacy,_ = previous.old_keys(other['identity'])
    for jobs in (singles['jobs'],other['jobs']):
        added = {j['key'] for j in jobs}
        need(legacy.isdisjoint(added) and len(added)==len(jobs),'unexpected historical overlap')
        legacy.update(added)
    registered = {j['scene']:j['pair'] for j in other['jobs'][::2]}
    all_rows = read(source.SOURCE,source.GRAPHS)
    available = {r['scene']:r for r in all_rows if r['paired']}
    need(len(registered)==90 and len(available)==168 and registered.keys()<=available.keys(),
         'different witness set')
    jobs = []
    for sid in sorted(available.keys()-registered.keys()):
        w = available[sid]
        scene,i = bank.SCENES[sid],w['init']
        need(tuple(w['controls_passed'])==GOALS,'two physical witnesses required')
        original = [j for j in other['jobs'][::2] if bank.SCENES[j['scene']].objects==scene.objects]
        need(len(original)==1,'missing counterpart')
        twin = original[0]
        need(bank.SCENES[twin['scene']].arena!=scene.arena and all(
             scene.detail(g)==bank.SCENES[twin['scene']].detail(g) for g in bank.ASSIGNMENTS),'unmatched instructions')
        keys = {g:base.sim.Trial(sid,i,g).key(budget=280 if g not in GOALS else 560,**other['identity'])
                for g in bank.ASSIGNMENTS}
        reuse = [g for g in keys if keys[g] in legacy]
        need(reuse in ([],list(bank.ASSIGNMENTS[:4])),'unexpected earlier trial')
        jobs.append(dict(scene=sid,init=i,start=scene.start(i)['start_id'],keys=keys,reuse=reuse,
                         twin=twin['pair'],same_layout=i==twin['init'],twin_admitted=twin['pair'] in proof['pairs']))
    # A complete first group is needed for all six slots, never select by policy result.
    jobs.sort(key=lambda j:(bool(j['reuse']),j['scene']))
    unique = {k for j in jobs for k in j['keys'].values()}
    need(len(jobs)==78 and len(unique)==468 and len(unique & legacy)==32 and
         len({j['twin'] for j in jobs})==78 and len({j['start'] for j in jobs})==78 and not jobs[0]['reuse'],
         'incorrect complement')
    return dict(schema=VERSION,witness=source.GRAPHS,prior_admission=previous.REFERENCE,prior_singles=single_pin,
                identity=other['identity'],profile=previous.RESPONSE,horizon=other['horizon'],jobs=jobs)


@lru_cache(None)
def locked():
    plan = schedule()
    need(encode(read(HERE/'plan.json'))==encode(plan),'unregistered roster')
    return plan,sha(encode(plan))


def inspect(k,row,cpu=None):
    jobs = locked()[0]['jobs']
    need(type(k) is int and 0<=k<len(jobs),'unknown position')
    j = jobs[k]
    scene,i = bank.SCENES[j['scene']],j['init']
    if cpu is None:
        return admission.cpu_reasons(scene,i,row)
    return admission.reasons(scene,i,dict(start_id=j['start'],cpu=cpu[k],gpu=row))


def report(rows,cpu=None):
    plan,pin = locked()
    need(len(rows)==len(plan['jobs']) and (cpu is None or len(cpu)==len(rows)),'incomplete handovers')
    passed,failed = [],{}
    for k,r in enumerate(rows):
        why = inspect(k,r,cpu)
        if why:
            failed[plan['jobs'][k]['scene']] = why
        else:
            passed.append(k)
    return dict(roster=pin,stage='cpu' if cpu is None else 'egl',cpu=sha(encode(cpu)) if cpu is not None else None,
                passed=passed,rejected=failed,rows=rows)


def parent(root,pin):
    doc = read(root/'cpu.json')
    need(pin==sha(encode(doc)) and encode(doc)==encode(report(doc['rows'])),'unverified CPU panel')
    return doc['rows']


def bounds(start,stop):
    need(type(start) is type(stop) is int and (start,stop) in ((0,1),(1,78)),'expected one pilot then 77 graphs')
    return range(start,stop)


def run(a):
    jobs = locked()[0]['jobs']
    indices = bounds(a.start,a.stop)
    root = a.root.resolve()
    if a.gpu is None:
        need(a.cpu is None and os.environ.get('CUDA_VISIBLE_DEVICES')=='','CPU gate only')
        if a.start==0:
            root.mkdir()
        mode,cpu = 'cpu',None
    else:
        mode,cpu = 'egl',parent(root,a.cpu)
    folder = root/mode
    rows = []
    if a.start==0:
        need(a.pilot is None,'unexpected pilot pin')
        folder.mkdir()
    else:
        first = read(folder/'0.json')
        need(sha(encode(first))==a.pilot,'wrong pilot')
        inspect(0,first,cpu)
        rows.append(first)
    session = folder/f'session-{a.start}'
    session.mkdir()
    need(configure(session)==prior()['stack'] and verify_assets()==124,'asset or stack drift')
    context = nullcontext() if cpu is None else admission.camera.exclusive_device(a.gpu)
    with context as egl:
        for k in indices:
            j = jobs[k]
            scene,i = bank.SCENES[j['scene']],j['init']
            work = folder/str(k)
            work.mkdir()
            save(work/'ticket.json',dict(roster=locked()[1],slot=k,start=j['start'],stage=mode))
            if cpu is None:
                row = admission.measure_cpu(scene,i,work,goals=GOALS)
            else:
                need(encode(read(root/'cpu'/f'{k}.json'))==encode(cpu[k]),'different CPU evidence')
                row = admission.measure_gpu(scene,i,work,egl,goals=GOALS)
            why = inspect(k,row,cpu)
            save(folder/f'{k}.json',row)
            rows.append(row)
            print(mode,k,j['scene'],why,sha(encode(row)),flush=True)
    if a.start:
        doc = report(rows,cpu)
        save(root/(mode+'.json'),doc)
        print('SEALED',sha(encode(doc)),len(doc['passed']),doc['rejected'],flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--freeze',action='store_true')
    action.add_argument('--root',type=Path)
    for flag in ('start','stop','gpu'):
        parser.add_argument('--'+flag,type=int)
    parser.add_argument('--pilot')
    parser.add_argument('--cpu')
    a = parser.parse_args()
    if a.freeze:
        save(HERE/'plan.json',schedule())
        print(locked()[1])
    else:
        run(a)
