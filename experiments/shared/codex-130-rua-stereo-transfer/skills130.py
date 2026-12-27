"""Versioned stereo skill check. Development and transfer are separate, mutually exclusive roots."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'codex-129-rua-living-skills'))
from gate129 import (ROOT, SCENE, admission, checked, configure, encode, jaw, need, pc, prior, raw,
                     read, save, sensor, sha, trial, v, verify_files)

VERSION = 'rua-stereo-skill-130-v1'
GATE = 'acdc19e1afccdceba96b1998231b729af15cf589341e6071402bbf9991e0191c'
TOOL = ROOT/'scripts/vla_diag_atlas_stereo_tool.py'
PIN = 'ca114540c5525fc7ef282be6803d3cc428de01829244abec8b883ca69fa20192'
SPLITS = {'dev': (0,), 'transfer': (1,2,3,4)}


def proof():
    need(sha(raw(TOOL)) == PIN, 'changed visual tool')
    return checked(HERE.parent/'codex-129-rua-living-skills/gate.json', GATE)


def key(t):
    need(t == trial(t.init,t.goal), 'unregistered control')
    return t.key(policy=jaw.PROTOCOL, adapter=PIN, budget=pc.N, reset_seed=0)


def plan():
    gate = proof()
    keys = [key(trial(i,g)) for i,g in pc.PLAN]
    need(len(keys) == len(set(keys)) == 20 and not set(keys).intersection(gate['keys']), 'duplicate keys')
    return dict(version=VERSION, gate=GATE, scene=SCENE.id, tool=PIN, profile=jaw.PROTOCOL,
                splits={k:list(v) for k,v in SPLITS.items()}, keys=keys)


def locked():
    doc = read(HERE/'plan.json')
    need(encode(doc) == encode(plan()), 'unexpected roster')
    return doc


def sense(root, source, i, axis):
    entry = proof()['estimates'][i]
    packet = v.payload(source,entry)
    inputs = sha(encode(entry['views']))
    save(root/f'lock-{i}.json',dict(init=i,inputs=inputs,tool=PIN))
    env = {k:os.environ[k] for k in ('PATH','PYTHONPATH','LD_LIBRARY_PATH') if k in os.environ}
    env['PYTHONPATH'] = os.pathsep.join(p for p in env.get('PYTHONPATH','').split(os.pathsep)
                                      if p and Path(p).resolve() != ROOT)
    env.update(CUDA_VISIBLE_DEVICES='', PYTHONNOUSERSITE='1', OMP_NUM_THREADS='1',
               OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1')
    with tempfile.TemporaryDirectory() as tmp:
        start = time.monotonic_ns()
        result = subprocess.run([sys.executable,'-B',str(TOOL)], input=packet, cwd=tmp, env=env,
                                check=True, stdout=subprocess.PIPE, timeout=40)
        elapsed = time.monotonic_ns()-start
    need(len(result.stdout) < 2048, 'oversized output')
    p = json.loads(result.stdout)
    v.validate(p)
    if 'locations' in p:
        with np.load(source/str(i)/(sensor.CAMERAS[1]+'.npz'),allow_pickle=False) as f:
            arm = f['eef_xyzw']
        need(sha(arm.tobytes()) == entry['views'][sensor.CAMERAS[1]]['fields']['eef_xyzw'] and
             np.allclose(p['locations']['orientation'],jaw.orientation(axis,arm[3:]),atol=1e-9,rtol=0),
             'incorrect jaw transform')
    save(root/f'vision{i}.json', p)
    receipt = dict(init=i, inputs=inputs, prediction=sha(encode(p)), missing=p.get('missing'), tool_ns=elapsed)
    save(root/f'measurement-{i}.json', receipt)
    return receipt


def run_one(root, index, replay=False):
    i,g = pc.PLAN[index]
    t = trial(i,g)
    name = key(t)
    folder = root/name
    if replay:
        need(read(folder/'lock.json') == dict(index=index,key=name) and not (folder/'replay.json').exists(),
             'incorrect replay request')
        actions = np.load(folder/'actions.npy',allow_pickle=False)
        targets = None
    else:
        p = read(root/f'vision{i}.json')
        need(sha(encode(p)) == read(root/f'measurement-{i}.json')['prediction'], 'estimate drift')
        targets = v.targets(p,g)
        need(np.asarray(targets).shape == (14,8), 'no fallback allowed')
        actions = None
        folder.mkdir()
        save(folder/'lock.json',dict(index=index,key=name))
        admission.task_file(t.scene,i,g,folder)
    env = pc.smoke.handover_from(t,folder,None,proof())
    try:
        start = time.monotonic_ns()
        data, receipts, executed = pc.episode(env,t,actions,targets=targets)
        elapsed = time.monotonic_ns()-start
    finally:
        env.close()
    if replay:
        need(encode(data) == encode(read(folder/'primary.json')) and receipts is None,
             'different motion or physics in child')
        save(folder/'replay.json',sha(encode(data)))
        return
    with (folder/'actions.npy').open('xb') as f:
        np.save(f,executed,allow_pickle=False)
    save(folder/'primary.json',data)
    subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'--replay',str(root),'--index',str(index)],
                   check=True,timeout=150)
    digest = read(folder/'replay.json')
    need(digest == sha(encode(data)), 'invalid replay receipt')
    row = dict(init=i, goal=g, key=name, physical=data, receipts=receipts, replay=digest, wall_ns=elapsed)
    save(folder/'receipt.json',row)
    print('verified',index,flush=True)
    return row


def report(split, estimates, rows):
    roster = locked()
    gate = proof()
    ids = SPLITS[split]
    need(len(estimates) == len(ids) and len(rows) == 4*len(ids), 'partial partition')
    available = []
    wall = 0
    for pos, (i, e) in enumerate(zip(ids, estimates, strict=True)):
        need(set(e) == {'init','inputs','prediction','missing','tool_ns'} and e['init'] == i and
             e['inputs'] == sha(encode(gate['estimates'][i]['views'])) and type(e['tool_ns']) is int and
             e['tool_ns'] > 0 and re.fullmatch('[0-9a-f]{64}',e['prediction']), 'unbound estimate')
        if e['missing'] is not None:
            v.validate(dict(missing=e['missing']))
            need(e['prediction'] == sha(encode(dict(missing=e['missing']))), 'missing pin')
        else:
            available.append(i)
        for offset, row in enumerate(rows[pos*4:pos*4+4]):
            idx = i*4+offset
            _,g = pc.PLAN[idx]
            name = roster['keys'][idx]
            if e['missing'] is not None:
                need(row == dict(init=i,goal=g,key=name,missing=e['missing']), 'control on NC')
                continue
            control = row.copy()
            ns = control.pop('wall_ns')
            need(type(ns) is int and ns > 0, 'invalid wall clock')
            wall += ns
            # Validate 031's outcome schema, but bind identity to this physical workspace.
            pc.check_row(i,g,control,lambda _:name)
    summary = v.group(rows)
    completed = len(available)*4
    need(summary['pairs'] == summary['equal_prefix'] == completed//2, 'unequal pick prefixes')
    summary.update(available=available, completed=completed, cpu_replays=completed, tool_calls=len(ids),
                   agent_calls=0, ticks=pc.N*completed, sim_s=14*completed, wall_ns=wall,
                   tool_ns=sum(e['tool_ns'] for e in estimates))
    return dict(plan=sha(encode(roster)),split=split,estimates=estimates,rows=rows,summary=summary)


def verify(path, split, pin=None):
    doc = read(path,pin)
    need(encode(doc) == encode(report(split,doc['estimates'],doc['rows'])), 'summary drift')
    return doc


def run(root, source, split):
    locked()
    verify_files(True)
    if split == 'transfer':
        verify(HERE/'dev.json','dev')
    root.mkdir(parents=True)
    need(configure(root) == prior()['stack'], 'simulator drift')
    axis = jaw.verify_robot()
    estimates = [sense(root,source,i,axis) for i in SPLITS[split]]
    rows = []
    for entry in estimates:
        i = entry['init']
        for index in range(4*i,4*i+4):
            _,g = pc.PLAN[index]
            if entry['missing'] is not None:
                rows.append(dict(init=i,goal=g,key=key(trial(i,g)),missing=entry['missing']))
            else:
                rows.append(run_one(root,index))
    save(root/(split+'.json'),report(split,estimates,rows))
    return verify(root/(split+'.json'),split)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run',type=Path)
    mode.add_argument('--replay',type=Path)
    mode.add_argument('--verify',choices=SPLITS)
    ap.add_argument('--split',choices=SPLITS)
    ap.add_argument('--index',type=int,choices=range(20))
    ap.add_argument('--source',type=Path)
    args = ap.parse_args()
    if args.replay:
        need(os.environ.get('CUDA_VISIBLE_DEVICES') == '' and args.index is not None, 'CPU replay')
        run_one(args.replay,args.index,True)
    elif args.verify:
        print(verify(HERE/(args.verify+'.json'),args.verify)['summary'])
    else:
        need(args.source and args.split, 'missing split or source')
        print(run(args.run.resolve(),args.source.resolve(strict=True),args.split)['summary'])
