"""Launch confirmed dual-transfer keys only. New episodes require an isolated GPU and a pinned worker."""
from __future__ import annotations

import argparse
import gc
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

from gate121 import (BUDGET, HERE, admission, bank, base, configure, encode, locked, need, prior,
                     read, report, save, sha, verify_assets)
from resume110 import exclusive, policy_profile
from vla_diag_atlas_metrics import clock_report

ADMISSION = '849f61218f5fca3f3d29506223ce6352a720d5fe5634715d38c027933bc3357f'
CPU = 'd66b5ec4b28b0ca487537f29a3bac0f5060be771b1f1582c07f7f4eb374d5ca8'
SHARDS = 4


def dispatch():
    plan = locked()
    proof = read(HERE/'admission.json')
    need(sha(encode(proof))==ADMISSION and proof==report(plan,proof['rows']) and proof['pairs'], 'changed admission')
    need(sha(encode([r['cpu'] for r in proof['rows']])+b'\n')==CPU, 'unknown reset pair')
    return plan,proof


def slots(proof,shard):
    need(type(shard) is int and -1<=shard<SHARDS,'unknown shard')
    ids = proof['pairs'][:1] if shard==-1 else proof['pairs'][1+shard::SHARDS]
    return [slot for i in ids for slot in (i*2,i*2+1)]


def branch(plan,proof,i):
    need(type(i) is int and i>=0 and i//2 in proof['pairs'], 'not admitted')
    j = plan['jobs'][i]
    t = base.sim.Trial(j['scene'],j['init'],j['goal'])
    need(i==j['slot'] and i//2==j['pair'] and j['key']==t.key(budget=BUDGET,**plan['identity']), 'wrong dispatch')
    return t,j['key'],proof['rows'][j['pair']]


def verify_row(plan,proof,i,row):
    t,key,pair = branch(plan,proof,i)
    meta = base.breadth.item(t.scene_id,t.init,t.goal,pair['cpu'][0]['end'])
    base.breadth.checked_result(meta,row,BUDGET,plan['identity'])
    obs = row['online']
    ticks = list(range(1,BUDGET+1,plan['horizon']))
    need(set(obs)=={'clock','query_ticks','changed_queries','changed_frames','worker_ms_p50_p95'} and
         obs['query_ticks']==ticks and obs['changed_queries']==obs['changed_frames']==[], 'query drift')
    a,b = obs['worker_ms_p50_p95']
    span = obs['clock']['full']
    need(type(a) is type(b) is float and 0<=a<=b and np.isfinite(b) and
         span['complete_calls']==len(ticks)==47 and span['inflight_calls']==0 and
         0<span['blocked_s']==span['request_union_s']==span['request_sum_s'], 'clock drift')
    p = row['physical']['process']
    need(row['key']==key and set(p['stable_grips'])=={bank.inst(x) for x,_ in t.scene.assignments(t.goal)} and
         set(p['collateral']['by_body'])=={bank.inst(bank.BYSTANDER)}, 'wrong targets or monitored objects')
    return meta


def replay(root,i):
    from layer121 import reference
    plan,proof = reference()
    t,key,pair = branch(plan,proof,i)
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and not os.environ.get('ATLAS_POLICY_DEVICE'),'CPU only')
    folder = root/key
    save(folder/'replay.lock',key)
    commands = np.load(folder/'actions.npy',allow_pickle=False)
    env = admission.handover(t,folder,None,pair)
    try:
        acts,physical,detail,obs = base.sim.episode(env,t,BUDGET,replay=commands)
    finally:
        env.close()
    first = read(folder/'primary.json')
    clock = first['private'].pop('clock')
    expected = clock_report(clock,BUDGET,physical['process']['terminal']['strict_first'])
    need(np.array_equal(acts,commands) and obs is None and len(detail['states'])==BUDGET and
         encode(physical)==encode(first['physical']) and encode(first['private'])==encode(detail) and
         encode(expected)==encode(first['online']['clock']), 'replay or clock mismatch')
    save(folder/'replay.json',dict(key=key,digest=sha(encode(physical))))


def execute(plan,proof,i,root,client,egl,profile):
    t,key,pair = branch(plan,proof,i)
    folder = root/key
    folder.mkdir()
    save(folder/'attempt.json',dict(slot=i,key=key,admission=sha(encode(proof)),profile=profile))
    env = admission.handover(t,folder,egl,pair)
    try:
        actions,physical,detail,online = base.sim.episode(env,t,BUDGET,client=client)
    finally:
        env.close()
        del env
        gc.collect()
    with (folder/'actions.npy').open('xb') as stream:
        np.save(stream,actions,allow_pickle=False)
    save(folder/'primary.json',dict(physical=physical,private=detail,online=online))
    cp = dict(os.environ,CUDA_VISIBLE_DEVICES='')
    for name in ('MUJOCO_EGL_DEVICE_ID','ATLAS_POLICY_DEVICE','ATLAS_TBD','ATLAS_QWEN','ATLAS_TBD_SOURCE'):
        cp.pop(name,None)
    subprocess.run([sys.executable,str(Path(__file__).resolve()),'--replay',str(root),'--slot',str(i)],
                   check=True,timeout=240,env=cp)
    digest = sha(encode(physical))
    need(read(folder/'replay.json')==dict(key=key,digest=digest),'missing independent replay')
    ms = online.pop('worker_ms')
    need(len(ms)==47 and np.isfinite(ms).all() and min(ms)>=0,'invalid timing')
    online['worker_ms_p50_p95'] = np.percentile(ms,[50,95]).tolist()
    row = dict(key=key,goal=t.goal,condition='clean',physical=physical,online=online,replay=digest,effect=None)
    verify_row(plan,proof,i,row)
    return row


def read_receipt(plan,proof,i,doc,profile):
    need(set(doc)=={'slot','admission','profile','exclusive_at_end','result'} and doc['slot']==i and
         doc['admission']==sha(encode(proof)) and doc['profile']==profile and type(doc['exclusive_at_end']) is bool,
         'unbound receipt')
    verify_row(plan,proof,i,doc['result'])
    return doc


def run(a):
    from layer121 import reference, RESPONSE
    plan,proof = reference()
    need(a.profile_only or a.pin==RESPONSE, 'only the independently qualified reference layer is open')
    root = a.run.resolve()
    root.mkdir(parents=True,exist_ok=True)
    def recorded(i):
        return read_receipt(plan,proof,i,read(root/plan['jobs'][i]['key']/'receipt.json'),a.pin)
    if a.shard>=0:
        pilot = [recorded(k) for k in slots(proof,-1)]
        need(a.pilot==sha(encode(pilot)), 'confirm both pilot receipts first')
    remaining = []
    if a.pin:
        for i in slots(proof,a.shard):
            if (root/plan['jobs'][i]['key']).exists():
                recorded(i)  # An unresolved attempt fails rather than retrying the model.
            else:
                remaining.append(i)
        if not remaining:
            return
    session = root/f'shard-{a.shard}-attempt-{a.attempt}'
    session.mkdir()
    save(session/'assigned.json',remaining)
    need(configure(session)==prior()['stack'] and verify_assets()==124,'runtime drift')
    path = base.gate.NATIVE.entry
    with base.sim.exclusive_device(a.gpu) as egl, base.sim.policy_worker(path,a.worker_python,a.dependencies) as client:
        base.gate.handshake(client.info,path.read_bytes(),base.gate.NATIVE)
        client.smoke_check()
        need(exclusive(client,a.gpu),'device busy during warmup')
        profile = policy_profile(client)
        save(session/'synthetic.json',profile)
        print('PROFILE',sha(encode(profile)),flush=True)
        if a.profile_only:
            return
        need(a.pin==sha(encode(profile)),'different action profile')
        for i in remaining:
            need(exclusive(client,a.gpu),'device no longer exclusive')
            row = execute(plan,proof,i,root,client,egl,a.pin)
            isolated = exclusive(client,a.gpu)
            doc = dict(slot=i,admission=sha(encode(proof)),profile=a.pin,exclusive_at_end=isolated,result=row)
            save(root/row['key']/'receipt.json',doc)
            print('VERIFIED',i,row['goal'],row['replay'],flush=True)
            need(isolated,'shared device; preserve this receipt and stop')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run',type=Path)
    mode.add_argument('--replay',type=Path)
    p.add_argument('--slot',type=int)
    p.add_argument('--gpu',type=int)
    p.add_argument('--worker-python',type=Path)
    p.add_argument('--dependencies')
    p.add_argument('--attempt',type=int)
    p.add_argument('--shard',type=int,choices=range(-1,SHARDS),default=-1)
    p.add_argument('--profile-only',action='store_true')
    p.add_argument('--pin')
    p.add_argument('--pilot')
    a = p.parse_args()
    if a.replay:
        replay(a.replay.resolve(),a.slot)
    else:
        need(a.gpu is not None and a.attempt is not None and a.attempt>=0 and a.worker_python and
             a.dependencies and (a.profile_only!=bool(a.pin)), 'missing device, run identity or worker')
        run(a)
