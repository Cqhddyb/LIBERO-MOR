"""Matched physical reset gate. No policies, replacement samples or reissuing a trial."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from multiprocessing import get_context
import os
from pathlib import Path
import subprocess

import plan224 as p
from plan224 import HERE, bins, encode, need, old, read, save, sha
import gate187 as g

PLAN = '498672c26d23ebc571c1602cd2596af4226e84dc3bb763ee6a0567180833db82'


@lru_cache(None)
def roster():
    plan, pin = p.locked()
    need(pin == PLAN and p.GOALS == g.BRANCHES and plan['pilot'] == 4 and
         read(HERE/'native.json') == dict(plan=pin,parser=sha(p.PARSER.read_bytes().replace(b'\r\n',b'\n')),
                                        bddl='1.0.1',parsed=180,physical_trials=0,policy_calls=0), 'plan or parser')
    return plan['jobs']


def scene(i):
    need(type(i) is int and 0 <= i < len(roster()), 'unregistered slot')
    return bins.SCENES[roster()[i]['scene']]


def ticket(i, stage):
    j = roster()[i]
    return dict(plan=PLAN, stage=stage, slot=i, start=j['start_id'], tasks=j['tasks'])


def inspect(row, parent=None):
    t = row['ticket']
    i = t['slot']
    s = scene(i)
    need(set(row) == {'ticket','branches'} and encode(t) == encode(ticket(i,'cpu' if parent is None else 'egl'))
         and len(row['branches']) == 2, 'wrong ticket or number of branches')
    a, b = row['branches']
    if parent is not None:
        need(parent['ticket']['slot'] == i and not inspect(parent), 'unqualified CPU parent')
        return g.admission.camera.gpu_check(parent['branches'][0]['state'], [a,b])
    reasons = []
    for branch in (a,b):
        reasons.extend(g.check(s,branch))
        if branch.get('support_ticks') != [11]*5:
            reasons.append('continuous_support')
    if encode(a) != encode(b):
        reasons.append('branch_mismatch')
    return sorted(set(reasons))


def population(parent):
    if parent is None:
        return list(range(len(roster())))
    need(encode(parent) == encode(panel(parent['rows'],False)), 'unverified CPU population')
    return parent['passed']


def panel(rows, pilot, parent=None, hardware=None):
    ids = population(parent)
    cpu = parent is None
    if pilot:
        ids = ids[:4 if cpu else 1]
    need(type(pilot) is bool and [r['ticket']['slot'] for r in rows] == ids, 'wrong order or missing starts')
    need(hardware is None if cpu else (type(hardware) is list and len(hardware) == 2 and
         all(isinstance(x,str) and x.strip() for x in hardware)), 'renderer identity')
    passed, rejected = [], {}
    for i,r in zip(ids, rows, strict=True):
        issues = inspect(r, None if cpu else parent['rows'][i])
        need(not any(k.startswith('exception:') for k in issues), 'inconclusive physical execution')
        if issues:
            rejected[str(i)] = issues
        else:
            passed.append(i)
    goals = Counter(v['semantic_id'] for i in passed for v in roster()[i]['tasks'])
    return dict(plan=PLAN, stage='cpu' if cpu else 'egl', hardware=hardware, pilot=pilot,
                parent=None if cpu else sha(encode(parent)), rows=rows, passed=passed, rejected=rejected,
                graphs=len(passed), requests=sum(goals.values()), semantic_sets=len(goals),
                both_surfaces=sum(n==2 for n in goals.values()), policy_calls=0, robot_witnesses=0)


def verify_device(gpu):
    raw = subprocess.check_output(['nvidia-smi','-i',str(gpu),'--query-gpu=name,driver_version',
                                   '--format=csv,noheader'],text=True,timeout=15).strip().split(', ')
    need(len(raw)==2 and all('\n' not in v for v in raw), 'unresolved GPU identity')
    return raw


def exclusive(gpu):
    raw = subprocess.check_output(['nvidia-smi','-i',str(gpu),'--query-compute-apps=pid',
                                   '--format=csv,noheader'],text=True,timeout=15)
    need(all(int(pid)==os.getpid() for pid in raw.split()), 'shared renderer')


def measure(folder,i,egl=None,gpu=None):
    work = folder/str(i)
    work.mkdir()
    receipt = ticket(i,folder.name)
    save(work/'ticket.json',receipt)
    if gpu is None:
        need(g.configure(work)==g.prior()['stack'], 'physics stack')
        branches = g.cpu(scene(i),work)
    else:
        exclusive(gpu)
        branches = g.admission.measure_gpu(scene(i),0,work,egl,goals=p.GOALS)
        exclusive(gpu)
    row = dict(ticket=receipt,branches=branches)
    save(work/'pair.json',row)
    parent = None if gpu is None else read(folder.parent/'cpu'/str(i)/'pair.json')
    issues = inspect(row,parent)
    print(folder.name, i, sha(encode(row)), issues, flush=True)
    need(not any(why.startswith('exception:') for why in issues), 'environment error')
    return row


def run(root, workers, pilot_pin=None, gpu=None, cpu_pin=None):
    root = root.resolve()
    pilot = pilot_pin is None
    cpu = gpu is None
    stage = 'cpu' if cpu else 'egl'
    need(os.environ.get('CUDA_VISIBLE_DEVICES') == '' and cpu == (cpu_pin is None) and
         type(workers) is int and 1 <= workers <= (8 if cpu else 1), 'mode, device or workers')
    need(old.verify_assets() == p.locked()[0]['assets'], 'different assets')
    parent = None if cpu else read(root/'cpu.json')
    need(cpu or sha(encode(parent)) == cpu_pin, 'changed CPU receipt')
    ids = population(parent)
    n = 4 if cpu else 1
    hardware = None if cpu else verify_device(gpu)
    folder = root/stage
    if pilot:
        if cpu:
            root.mkdir()
        folder.mkdir()
        first, todo = [], ids[:n]
    else:
        prior = read(root/(stage+'_pilot.json'))
        first = prior['rows']
        need(sha(encode(prior)) == pilot_pin and encode(prior) == encode(panel(first,True,parent,hardware)),
             'pilot mismatch')
        todo = ids[n:]
    need(todo and all(not (folder/str(i)).exists() for i in todo), 'empty set or previously issued')
    session = folder/('pilot' if pilot else 'remaining')
    session.mkdir()
    save(session/'assigned.json',dict(plan=PLAN,slots=todo,pilot=pilot_pin,cpu=cpu_pin,hardware=hardware))
    need(g.configure(session)==g.prior()['stack'], 'changed stack')
    if cpu:
        rows = []
        with ProcessPoolExecutor(max_workers=workers,mp_context=get_context('spawn')) as pool:
            for k in range(0,len(todo),workers):
                futures = [pool.submit(measure,folder,i) for i in todo[k:k+workers]]
                rows.extend(f.result() for f in futures)
    else:
        with g.admission.camera.exclusive_device(gpu) as egl:
            rows = [measure(folder,i,egl,gpu) for i in todo]
        need(hardware == verify_device(gpu), 'device changed')
    doc = panel(first+rows,pilot,parent,hardware)
    for row in doc['rows']:
        work = folder/str(row['ticket']['slot'])
        need(encode(row)==encode(read(work/'pair.json')) and row['ticket']==read(work/'ticket.json'),
             'readback mismatch')
    save(root/(stage+('_pilot' if pilot else '')+'.json'),doc)
    pin = sha(encode(doc))
    save(session/'complete.json',pin)
    print('SEALED',stage,pin,len(doc['passed']),len(doc['rejected']))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root',required=True,type=Path)
    ap.add_argument('--workers',type=int,default=1)
    ap.add_argument('--pilot-pin')
    ap.add_argument('--gpu',type=int)
    ap.add_argument('--cpu-pin')
    run(**vars(ap.parse_args()))
