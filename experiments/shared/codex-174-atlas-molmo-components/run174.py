"""Restricted Atlas component run: pinned synthetic layer, sequential arms, fresh CPU replay."""
import argparse
import gc
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

import plan174 as original
from plan174 import PROFILE, SHARDS, admission, base, encode, gate, need, read, save, sha
from gate121 import configure, prior, verify_assets
from resume110 import exclusive
from vla_diag_atlas_metrics import clock_report


def select_panel(number):
    if number==174:
        return original
    need(number==182,'unknown panel')
    sys.path.insert(0,str(original.HERE.parent/'codex-182-atlas-molmo-workspaces'))
    import plan182
    return plan182


def inspect(root,i,panel=original):
    tag = panel.ticket(i)
    path = root/tag['key']
    need(encode(read(path/'attempt.json'))==encode(tag) and read(path/'replay.lock')==tag['key'],
         'unresolved attempt or replay')
    doc = read(path/'receipt.json')
    panel.check(i,doc)
    need(read(path/'replay.json')==dict(key=tag['key'],digest=doc['result']['replay']), 'replay mismatch')
    return doc


def authorize(root,shard,pin,panel=original):
    ids = panel.slots(shard)
    if shard==-1:
        need(pin is None,'pilot does not accept a pin')
    else:
        pilot = [inspect(root,i,panel) for i in panel.slots(-1)]
        need(pin==sha(encode(pilot)),'verify all six pilot trials first')
    todo = []
    for i in ids:
        if (root/panel.ticket(i)['key']).exists():
            inspect(root,i,panel)  # Never reissue an unresolved action.
        else:
            todo.append(i)
    return todo


def replay(root,i,panel=original):
    trial,budget,_,pair,key = panel.branch(i)
    path = root/key
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and not os.environ.get('ATLAS_POLICY_DEVICE') and
         not os.environ.get('ATLAS_MOLMO') and encode(read(path/'attempt.json'))==encode(panel.ticket(i)),
         'not a bound CPU replay')
    save(path/'replay.lock',key)
    tape = np.load(path/'actions.npy',allow_pickle=False)
    env = admission.handover(trial,path,None,pair)
    try:
        actions,physical,detail,online = base.sim.episode(env,trial,budget,replay=tape)
    finally:
        env.close()
    primary = read(path/'primary.json')
    stamps = primary['private'].pop('clock')
    clock = clock_report(stamps,budget,physical['process']['terminal']['strict_first'])
    need(online is None and len(detail['states'])==budget and np.array_equal(actions,tape) and
         encode(primary['private'])==encode(detail) and encode(primary['physical'])==encode(physical) and
         encode(primary['online']['clock'])==encode(clock),'action, physical trace or clock drift')
    save(path/'replay.json',dict(key=key,digest=sha(encode(physical))))


def episode(root,i,client,egl,panel=original):
    trial,budget,_,pair,key = panel.branch(i)
    path = root/key
    path.mkdir()
    save(path/'attempt.json',panel.ticket(i))
    env = admission.handover(trial,path,egl,pair)
    try:
        actions,physical,detail,online = base.sim.episode(env,trial,budget,client=client)
    finally:
        env.close()
        del env
        gc.collect()
    with (path/'actions.npy').open('xb') as stream:
        np.save(stream,actions,allow_pickle=False)
    save(path/'primary.json',dict(physical=physical,private=detail,online=online))
    cpu = dict(os.environ,CUDA_VISIBLE_DEVICES='')
    for name in ('MUJOCO_EGL_DEVICE_ID','ATLAS_POLICY_DEVICE','ATLAS_MOLMO'):
        cpu.pop(name,None)
    subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'--replay',str(root),'--slot',str(i),
                    '--panel','174' if panel is original else '182'],
                   check=True,timeout=240,env=cpu)
    digest = sha(encode(physical))
    need(read(path/'replay.json')==dict(key=key,digest=digest),'missing independent replay')
    ms = online.pop('worker_ms')
    need(len(ms)*client.spec['native_replan_horizon']==budget and np.isfinite(ms).all() and min(ms)>0,
         'incomplete worker timing')
    online['worker_ms_p50_p95'] = np.percentile(ms,[50,95]).tolist()
    return dict(key=key,goal=trial.goal,condition=trial.condition,physical=physical,online=online,replay=digest,effect=None)


def run(args):
    panel = select_panel(args.panel)
    root = args.run.resolve()
    root.mkdir(exist_ok=True)
    todo = authorize(root,args.shard,args.pilot,panel)
    need(todo,'nothing to dispatch')
    session = root/f'session-{args.shard}-{args.attempt}'
    session.mkdir()
    save(session/'assigned.json',dict(roster=panel.locked()[3],slots=todo))
    need(configure(session)==prior()['stack'] and verify_assets()==124,'runtime drift')
    with base.sim.exclusive_device(args.gpu) as egl, \
         base.sim.policy_worker(gate.ENTRY,args.worker_python,args.dependencies) as client:
        profile = gate.profile(client,args.gpu)
        save(session/'synthetic.json',profile)
        need(sha(encode(profile))==PROFILE,'different response layer')
        print('PROFILE',PROFILE,flush=True)
        for i in todo:
            need(exclusive(client,args.gpu),'shared device before issue')
            row = episode(root,i,client,egl,panel)
            doc = dict(ticket=panel.ticket(i),result=row,exclusive_at_end=exclusive(client,args.gpu))
            save(root/row['key']/'receipt.json',doc)
            inspect(root,i,panel)
            print('VERIFIED',i,row['goal'],row['replay'],flush=True)
    pin = sha(encode([inspect(root,i,panel) for i in panel.slots(args.shard)]))
    save(session/'complete.json',pin)
    print('SEALED',args.shard,len(panel.slots(args.shard)),pin,flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run',type=Path)
    mode.add_argument('--replay',type=Path)
    p.add_argument('--panel',type=int,choices=(174,182),default=174)
    p.add_argument('--slot',type=int)
    p.add_argument('--gpu',type=int)
    p.add_argument('--worker-python',type=Path)
    p.add_argument('--dependencies')
    p.add_argument('--attempt',type=int,default=0)
    p.add_argument('--shard',type=int,choices=range(-1,SHARDS),default=-1)
    p.add_argument('--pilot')
    a = p.parse_args()
    if a.replay:
        replay(a.replay.resolve(),a.slot,select_panel(a.panel))
    else:
        need(a.gpu is not None and a.attempt>=0 and a.worker_python and a.dependencies,'missing worker')
        run(a)
