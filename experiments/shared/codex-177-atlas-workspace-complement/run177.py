"""Exclusive lockstep single and dual requests, with independent no-render action replay."""
import argparse
import gc
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

from plan177 import (SHARDS, RESPONSE, admission, base, branch, check, encode, locked,
                     need, read, save, sha, slots, ticket)
from gate121 import configure, prior, verify_assets
from resume110 import exclusive, policy_profile
from vla_diag_atlas_metrics import clock_report


def inspect(root,i):
    tag = ticket(i)
    path = root/tag['key']
    need(encode(read(path/'attempt.json')) == encode(tag) and read(path/'replay.lock') == tag['key'],
         'unresolved attempt or replay')
    doc = read(path/'receipt.json')
    check(i,doc)
    need(read(path/'replay.json') == dict(key=tag['key'],digest=doc['result']['replay']), 'replay mismatch')
    return doc


def authorize(root,shard,pin):
    if shard == -1:
        need(pin is None, 'pilot does not accept a pin')
    else:
        pilot = [inspect(root,i) for i in slots(-1)]
        need(pin == sha(encode(pilot)), 'verify the pilot before continuing')
    remaining = []
    for i in slots(shard):
        if (root/ticket(i)['key']).exists():
            inspect(root,i)  # Never reissue an unknown action, even on a new session.
        else:
            remaining.append(i)
    return remaining


def replay(root,i):
    t,j,pair = branch(i)
    path = root/j['key']
    need(os.environ.get('CUDA_VISIBLE_DEVICES') == '' and not os.environ.get('ATLAS_POLICY_DEVICE') and
         encode(read(path/'attempt.json')) == encode(ticket(i)), 'not a bound CPU replay')
    save(path/'replay.lock',j['key'])
    tape = np.load(path/'actions.npy',allow_pickle=False)
    env = admission.handover(t,path,None,pair)
    try:
        commands, physical, detail, online = base.sim.episode(env,t,j['budget'],replay=tape)
    finally:
        env.close()
    original = read(path/'primary.json')
    stamps = original['private'].pop('clock')
    clock = clock_report(stamps,j['budget'],physical['process']['terminal']['strict_first'])
    need(online is None and len(detail['states']) == j['budget'] and np.array_equal(commands,tape) and
         encode(original['private']) == encode(detail) and encode(original['physical']) == encode(physical) and
         encode(original['online']['clock']) == encode(clock), 'action, physical trace or clock drift')
    save(path/'replay.json',dict(key=j['key'],digest=sha(encode(physical))))


def episode(root,i,client,egl):
    t,j,pair = branch(i)
    path = root/j['key']
    path.mkdir()
    save(path/'attempt.json',ticket(i))
    # Validate the actual BDDL reset and both RGB views against the paired handover.
    env = admission.handover(t,path,egl,pair)
    try:
        commands,physical,detail,online = base.sim.episode(env,t,j['budget'],client=client)
    finally:
        env.close()
        del env
        gc.collect()
    with (path/'actions.npy').open('xb') as stream:
        np.save(stream,commands,allow_pickle=False)
    save(path/'primary.json',dict(physical=physical,private=detail,online=online))
    cpu = dict(os.environ,CUDA_VISIBLE_DEVICES='')
    for k in ('MUJOCO_EGL_DEVICE_ID','ATLAS_POLICY_DEVICE','ATLAS_TBD','ATLAS_QWEN','ATLAS_TBD_SOURCE'):
        cpu.pop(k,None)
    subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'--replay',str(root),'--slot',str(i)],
                   check=True,timeout=240,env=cpu)
    digest = sha(encode(physical))
    need(read(path/'replay.json') == dict(key=j['key'],digest=digest), 'missing replay proof')
    ms = online.pop('worker_ms')
    need(len(ms)==len(range(0,j['budget'],12)) and np.isfinite(ms).all() and min(ms)>0,'bad inference timing')
    online['worker_ms_p50_p95'] = np.percentile(ms,[50,95]).tolist()
    return dict(key=j['key'],goal=t.goal,condition=t.condition,physical=physical,online=online,replay=digest,effect=None)


def run(args):
    root = args.run.resolve()
    root.mkdir(exist_ok=True)
    todo = authorize(root,args.shard,args.pilot)
    need(todo, 'nothing to dispatch')
    session = root/f'session-{args.shard}-{args.attempt}'
    session.mkdir()
    save(session/'assigned.json',dict(roster=locked()[2],slots=todo))
    need(configure(session) == prior()['stack'] and verify_assets()==124, 'runtime drift')
    path = base.gate.NATIVE.entry
    with base.sim.exclusive_device(args.gpu) as egl, \
         base.sim.policy_worker(path,args.worker_python,args.dependencies) as client:
        base.gate.handshake(client.info,path.read_bytes(),base.gate.NATIVE)
        client.smoke_check()
        need(exclusive(client,args.gpu), 'device busy during warmup')
        profile = policy_profile(client)
        save(session/'synthetic.json',profile)
        need(sha(encode(profile)) == RESPONSE, 'not the same response layer')
        print('PROFILE',RESPONSE,flush=True)
        for i in todo:
            need(exclusive(client,args.gpu), 'shared device before issue')
            result = episode(root,i,client,egl)
            doc = dict(ticket=ticket(i),result=result,exclusive_at_end=exclusive(client,args.gpu))
            save(root/result['key']/'receipt.json',doc)
            inspect(root,i)
            print('VERIFIED',i,result['replay'],flush=True)
    docs = [inspect(root,i) for i in slots(args.shard)]
    save(session/'complete.json',sha(encode(docs)))
    print('SEALED',args.shard,len(docs),sha(encode(docs)),flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run',type=Path)
    mode.add_argument('--replay',type=Path)
    p.add_argument('--slot',type=int)
    p.add_argument('--gpu',type=int)
    p.add_argument('--worker-python',type=Path)
    p.add_argument('--dependencies')
    p.add_argument('--attempt',type=int,default=0)
    p.add_argument('--shard',type=int,choices=range(-1,SHARDS),default=-1)
    p.add_argument('--pilot')
    a = p.parse_args()
    if a.replay:
        replay(a.replay.resolve(),a.slot)
    else:
        need(a.gpu is not None and a.attempt>=0 and a.worker_python and a.dependencies, 'missing worker')
        run(a)
