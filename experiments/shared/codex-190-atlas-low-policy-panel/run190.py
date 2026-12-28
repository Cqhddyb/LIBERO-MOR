"""Issue each clean low-workspace job once. An unresolved action blocks its shard."""
from __future__ import annotations

import argparse
import gc
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

import plan190 as panel
from plan190 import ASSETS, base, branch, check, encode, g, gate, low, need, read, save, sha, slots
from resume110 import exclusive
from vla_diag_atlas_metrics import clock_report


def inspect(root, roster, i):
    _,_,tag = branch(roster,i)
    path = root/tag['key']
    need(encode(read(path/'attempt.json')) == encode(tag) and read(path/'replay.lock') == tag['key'],
         'unresolved attempt or replay')
    doc = read(path/'receipt.json')
    check(roster,i,doc)
    need(read(path/'replay.json') == dict(key=tag['key'],digest=doc['result']['replay']), 'missing CPU replay')
    return doc


def authorize(root, roster, shard, pilot):
    ids = slots(shard)
    if shard == -1:
        need(pilot is None, 'no prior pilot expected')
    else:
        need(pilot and sha(encode([inspect(root,roster,i) for i in slots(-1)])) == pilot, 'pilot mismatch')
    todo = []
    for i in ids:
        if (root/branch(roster,i)[2]['key']).exists():
            inspect(root,roster,i)
        else:
            todo.append(i)
    need(todo, 'no new keys')
    return todo


def replay(root, i, pin, plan_path):
    # Only the parent performs admission and starts the worker. Check the exact roster it verified.
    doc = read(plan_path)
    need(sha(encode(doc)) == pin and os.environ.get('CUDA_VISIBLE_DEVICES') == '' and
         not any(k.startswith('ATLAS_') for k in os.environ), 'unbound CPU process')
    t,proof,tag = branch((doc,pin),i)
    path = root/tag['key']
    need(encode(read(path/'attempt.json')) == encode(tag), 'unbound action file')
    save(path/'replay.lock',tag['key'])
    tape = np.load(path/'actions.npy',allow_pickle=False)
    env = low.handover(t,path,None,proof)
    try:
        commands,physical,detail,online = base.sim.episode(env,t,t.budget,replay=tape)
    finally:
        env.close()
    primary = read(path/'primary.json')
    stamps = primary['private'].pop('clock')
    clock = clock_report(stamps,t.budget,physical['process']['terminal']['strict_first'])
    need(online is None and len(detail['states']) == t.budget and np.array_equal(commands,tape) and
         encode(primary['private']) == encode(detail) and encode(primary['physical']) == encode(physical) and
         encode(primary['online']['clock']) == encode(clock), 'command, state, process or clock drift')
    save(path/'replay.json',dict(key=tag['key'],digest=sha(encode(physical))))


def episode(root, roster, i, client, egl, plan_path):
    t,proof,tag = branch(roster,i)
    key = tag['key']
    path = root/key
    path.mkdir()
    save(path/'attempt.json',tag)
    env = low.handover(t,path,egl,proof)
    try:
        commands,physical,detail,online = base.sim.episode(env,t,t.budget,client=client)
    finally:
        env.close()
        del env
        gc.collect()
    with (path/'actions.npy').open('xb') as out:
        np.save(out,commands,allow_pickle=False)
    save(path/'primary.json',dict(physical=physical,private=detail,online=online))
    cpu = {k:v for k,v in os.environ.items() if not k.startswith('ATLAS_') and k != 'MUJOCO_EGL_DEVICE_ID'}
    cpu['CUDA_VISIBLE_DEVICES'] = ''
    subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'--replay',str(root),'--slot',str(i),
                    '--pin',roster[1],'--plan',str(plan_path)],env=cpu,check=True,timeout=240)
    digest = sha(encode(physical))
    need(read(path/'replay.json') == dict(key=key,digest=digest), 'bad CPU receipt')
    ms = online.pop('worker_ms')
    need(len(ms) == len(online['query_ticks']) and np.isfinite(ms).all() and min(ms)>0, 'worker clock drift')
    online['worker_ms_p50_p95'] = np.percentile(ms,[50,95]).tolist()
    return dict(key=key,goal=t.goal,condition=t.condition,physical=physical,online=online,replay=digest,effect=None)


def run(args, roster, entry, profile, plan_path):
    root = args.run.resolve()
    root.mkdir(exist_ok=True)
    todo = authorize(root,roster,args.shard,args.pilot)
    session = root/f'session-{args.shard}-{args.attempt}'
    session.mkdir()
    save(session/'assigned.json',dict(roster=roster[1],slots=todo))
    need(g.configure(session) == g.prior()['stack'] and g.p.verify_assets() == ASSETS, 'stack or assets drift')
    with base.sim.exclusive_device(args.gpu) as egl, \
         base.sim.policy_worker(entry,args.worker_python,args.dependencies) as client:
        synthetic = profile(client,args.gpu)
        save(session/'synthetic.json',synthetic)
        need(sha(encode(synthetic)) == roster[0]['profile'] and
             client.spec['native_replan_horizon'] == roster[0]['horizon'], 'policy profile drift')
        print('PROFILE',roster[0]['profile'],flush=True)
        for i in todo:
            need(exclusive(client,args.gpu), 'device busy before issue')
            row = episode(root,roster,i,client,egl,plan_path)
            doc = dict(ticket=branch(roster,i)[2],result=row,exclusive_at_end=exclusive(client,args.gpu))
            save(root/row['key']/'receipt.json',doc)
            inspect(root,roster,i)
            print('VERIFIED',i,row['goal'],row['replay'],flush=True)
    rows = [inspect(root,roster,i) for i in slots(args.shard)]
    save(session/'receipts.json',rows)
    save(session/'complete.json',sha(encode(rows)))
    print('SEALED',args.shard,len(rows),sha(encode(rows)),flush=True)


def arguments():
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run',type=Path)
    mode.add_argument('--replay',type=Path)
    p.add_argument('--slot',type=int)
    p.add_argument('--pin')
    p.add_argument('--plan',type=Path)
    p.add_argument('--gpu',type=int)
    p.add_argument('--worker-python',type=Path)
    p.add_argument('--dependencies')
    p.add_argument('--shard',type=int,choices=range(-1,panel.SHARDS),default=-1)
    p.add_argument('--attempt',type=int,default=0)
    p.add_argument('--pilot')
    args = p.parse_args()
    if args.run:
        need(args.worker_python and args.dependencies and args.gpu is not None and args.attempt >= 0 and
             args.plan is args.slot is args.pin is None, 'missing worker or unexpected replay arguments')
    return args


if __name__ == '__main__':
    a = arguments()
    if a.replay:
        replay(a.replay.resolve(),a.slot,a.pin,a.plan)
    else:
        run(a,panel.locked(),gate.ENTRY,gate.profile,panel.HERE/'plan.json')
