"""One live language treatment per key. Refuse to overwrite or restart an unsettled attempt."""
from __future__ import annotations

import argparse
import gc
import json
import os
from pathlib import Path

from language108 import (LanguageClient, PARTS, TICKS, base, check, commands, core, encode, gate, jobs,
                         locked, need, paired, read, save, sha, store, trial)


def execute(folder,job,client,egl):
    folder.mkdir()
    save(folder/'attempt.json',job)
    t = trial(job)
    proxy = LanguageClient(client,t)
    env = base.sim.handover_from(t,folder,egl,base.camera())
    try:
        a,physical,detail,online = core.episode(env,t,TICKS,client=proxy,capture_until=48)
    finally:
        env.close()
        del env
        gc.collect()
    row = core.pack(job,a,physical,detail,online,locked())
    row.update(calls=proxy.calls)
    store(folder/'primary.json.gz',row)
    print('PHYSICAL',job['slot'],job['mode'],flush=True)


def replay(folder):
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='','CPU replay only')
    row = read(folder/'primary.json.gz')
    job = row['job']
    need(job==locked()['jobs'][job['slot']] and folder.name==job['key'],'changed replay identity')
    p,d = core.cpu_run(folder/'independent',trial(job),commands(row['actions']))
    need(encode(p)==encode(row['physical']) and encode(d)==encode(row['detail']),'independent replay failed')
    save(folder/'replay.json',core.replay_token(row))


def finish(folder,child,job):
    need(child.wait(timeout=240)==0,'incomplete CPU replay')
    row = read(folder/'primary.json.gz')
    row.update(replay=json.loads((folder/'replay.json').read_bytes()))
    check(row,job)
    store(folder/'verified.json.gz',row)
    print('VERIFIED',job['slot'],job['mode'],flush=True)


def verified(root,j):
    return check(read(root/j['key']/'verified.json.gz'),j)


def run(args):
    need(args.part in PARTS and args.shard in (0,1),'choose disjoint shard')
    root = args.run.resolve()
    root.mkdir(exist_ok=True,parents=True)
    if args.part=='other_starts':
        gate([verified(root,j) for j in jobs('development')])
    scheduled = jobs(args.part,args.shard)
    need(all(not (root/j['key']).exists() for j in scheduled),'prior attempt: inspect before resuming')
    run_dir = root/(args.part+'-'+str(args.shard))
    run_dir.mkdir()
    need(core.configure(run_dir)==core.prior()['stack'],'different simulator stack')
    path = base.gate.NATIVE.entry
    with base.sim.exclusive_device(args.gpu) as egl,base.sim.policy_worker(path,args.worker_python,args.dependencies) as client:
        base.gate.handshake(client.info,path.read_bytes(),base.gate.NATIVE)
        client.smoke_check()
        save(run_dir/'gate.json',dict(manifest=client.info,jobs=scheduled,plan=sha(encode(locked()))))
        print('WARMUP VERIFIED',args.part,args.shard,flush=True)
        pending = None
        try:
            for job in scheduled:
                folder = root/job['key']
                print('BEGIN',job['slot'],job['mode'],flush=True)
                execute(folder,job,client,egl)
                if pending is not None:
                    finish(*pending)
                pending = (folder,core.start_replay(folder,__file__),job)
            finish(*pending)
            pending = None
        finally:
            if pending is not None:
                pending[1].wait(timeout=240)
    rows = [verified(root,j) for j in scheduled]
    paired(rows)
    print('VERIFIED TOTAL',len(rows),flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run',type=Path)
    mode.add_argument('--replay',type=Path)
    ap.add_argument('--part',choices=list(PARTS))
    ap.add_argument('--shard',type=int,choices=(0,1))
    ap.add_argument('--gpu',type=int)
    ap.add_argument('--worker-python',type=Path)
    ap.add_argument('--dependencies')
    args = ap.parse_args()
    if args.replay:
        replay(args.replay)
    else:
        run(args)
