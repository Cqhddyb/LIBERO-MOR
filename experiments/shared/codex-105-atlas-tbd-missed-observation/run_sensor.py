"""One trial per key; the remaining starts require both validated development shards."""
from __future__ import annotations

import argparse
import gc
import json
import os
from pathlib import Path

from missing import (AT, MODES, TICKS, MissedUpdate, base, check, commands, core, delivered, effect,
                     encode, locked, matched, need, read, references, save, sha, store)

PARTS={'development':range(12), 'other_starts':range(12,60)}


def jobs(part,shard=None):
    return [j for j in locked()['jobs'] if j['slot'] in PARTS[part] and (shard is None or j['shard']==shard)]


def verified(root,job,controls):
    path=root/job['key']/'verified.json.gz'
    need(path.is_file(),'missing or unsettled trial')
    return check(read(path), job, controls[job['reference_index']])


def gate(rows):
    need([r['job'] for r in rows]==jobs('development'),'development incomplete')
    matched(rows)
    need({r['job']['mode'] for r in rows if r['effect']['status']=='eligible'}==set(MODES),
         'no valid delivery for a sensor')


def execute(folder,job,client,egl):
    folder.mkdir()
    save(folder/'attempt.json',job)
    t=references()[job['reference_index']][0]
    need(t.condition=='clean','no other interventions allowed')
    proxy=MissedUpdate(client,job['mode'])
    env=base.sim.handover_from(t,folder,egl,base.camera())
    try:
        a,physical,detail,online=core.episode(env,t,TICKS,client=proxy,capture_until=48)
    finally:
        env.close()
        del env
        gc.collect()
    need(proxy.calls==24 and online['changed_queries']==online['changed_frames']==[],'changed underlying session')
    if delivered(proxy.data,job):
        online.update(changed_queries=[AT],changed_frames=[AT])
    row=core.pack(job,a,physical,detail,online,locked())
    row.update(sensor=proxy.data)
    store(folder/'primary.json.gz',row)
    print('PHYSICAL',job['slot'],job['mode'],flush=True)


def replay(folder):
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='','CPU only')
    row=read(folder/'primary.json.gz')
    job=row['job']
    need(job==locked()['jobs'][job['slot']] and job['key']==folder.name, 'trial drift')
    t=references()[job['reference_index']][0]
    p,d=core.cpu_run(folder/'independent',t,commands(row['actions']))
    need(encode(p)==encode(row['physical']) and encode(d)==encode(row['detail']), 'independent replay mismatch')
    save(folder/'replay.json',core.replay_token(row))


def finish(folder,proc,job,controls):
    need(proc.wait(timeout=240)==0,'replay failed')
    row=read(folder/'primary.json.gz')
    ref=controls[job['reference_index']]
    row.update(effect=effect(row,ref),replay=json.loads((folder/'replay.json').read_bytes()))
    check(row,job,ref)
    store(folder/'verified.json.gz',row)
    print('VERIFIED',job['slot'],job['mode'],row['effect']['status'],flush=True)


def run(args):
    need(args.part in PARTS and args.shard in (0,1),'select one disjoint shard')
    root=args.run.resolve()
    root.mkdir(exist_ok=True,parents=True)
    controls=core.control_ledger()['rows']
    if args.part=='other_starts':
        gate([verified(root,j,controls) for j in jobs('development')])
    scheduled=jobs(args.part,args.shard)
    need(all(not (root/j['key']).exists() for j in scheduled),'previous attempt: stop for inspection')
    run_dir=root/(args.part+'-'+str(args.shard))
    run_dir.mkdir()
    need(core.configure(run_dir)==core.prior()['stack'],'simulator mismatch')
    path=base.gate.NATIVE.entry
    with base.sim.exclusive_device(args.gpu) as egl,base.sim.policy_worker(path,args.worker_python,args.dependencies) as client:
        base.gate.handshake(client.info,path.read_bytes(),base.gate.NATIVE)
        client.smoke_check()
        save(run_dir/'gate.json',dict(manifest=client.info,jobs=scheduled,plan=sha(encode(locked()))))
        print('WARMUP VERIFIED',args.part,args.shard,flush=True)
        pending=None
        try:
            for job in scheduled:
                folder=root/job['key']
                print('BEGIN',job['slot'],job['mode'],flush=True)
                execute(folder,job,client,egl)
                if pending is not None:
                    finish(*pending)
                pending=(folder,core.start_replay(folder,__file__),job,controls)
            finish(*pending)
            pending=None
        finally:
            if pending is not None:
                pending[1].wait(timeout=240)
    rows=[verified(root,j,controls) for j in scheduled]
    matched(rows)
    print('VERIFIED TOTAL',len(rows),flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    mode=ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run',type=Path)
    mode.add_argument('--replay',type=Path)
    ap.add_argument('--part',choices=list(PARTS))
    ap.add_argument('--shard',type=int,choices=(0,1))
    ap.add_argument('--gpu',type=int)
    ap.add_argument('--worker-python',type=Path)
    ap.add_argument('--dependencies')
    args=ap.parse_args()
    if args.replay:
        replay(args.replay)
    else:
        run(args)
