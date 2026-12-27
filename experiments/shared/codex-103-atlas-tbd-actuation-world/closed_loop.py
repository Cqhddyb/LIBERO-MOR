"""One full live episode per registered key, with a pipelined independent CPU replay."""
from __future__ import annotations

import argparse
import gc
import json
import math
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

from physical import (HERE, LAST, MODES, START, TICKS, actuation, base, commands, configure, cpu_run,
                      effect, encode, episode, locked, need, prior, read, save, sha, store, trial,
                      verify_controls, verify_stream)
from vla_diag_atlas_metrics import clock_report

CONTROL_PIN = 'd40b08406c602c75f06de51605773837b657bba9e6f5ba5fd36ecddfeb922bf2'


def control_ledger():
    obj=read(HERE/'controls.json.gz')
    need(sha(encode(obj))==CONTROL_PIN, 'control streams changed')
    return verify_controls(obj)


def context(job):
    return trial(job['reference_index'],job['mode'])


def replay_token(row):
    return dict(key=row['job']['key'],physical=sha(encode(row['physical'])),
                detail=sha(encode(row['detail'])),actions=row['physical']['commands_sha256'])


def check(row,job,ref):
    need(row['job']==job and row['plan']==sha(encode(locked())) and row['replay']==replay_token(row),'input or replay drift')
    body = row['physical']
    verify_stream(row['actions'],body,row['detail'])
    actuation(body['actuation'],job['mode'],1)
    need(type(row['detail']['target_touched_before_trigger']) is bool and row['effect']==effect(ref,row),'effect drift')
    return check_timing(row)


def check_timing(row, *, changed=()):
    job,body,o=row['job'],row['physical'],row['online']
    need(o['changed_queries']==o['changed_frames']==list(changed),'unexpected observation updates')
    base.clock(dict(o,changed_queries=[],changed_frames=[]),12)
    first=body['process']['terminal']['strict_first']
    computed=clock_report(row['timebase'],TICKS,first)
    for name,interval in computed.items():
        if interval is None:
            need(o['clock'][name] is None,'unexpected clock')
            continue
        actual=o['clock'][name]
        need(set(actual)==set(interval),'clock keys')
        for k,v in interval.items():
            need(v==actual[k] or (k in ('p50_ms','p95_ms') and v is not None and
                 math.isclose(v,actual[k],rel_tol=1e-12)), 'clock drift: '+k)
    ms=np.asarray(row['worker_ms'])
    need(ms.shape==(24,) and np.isfinite(ms).all() and np.min(ms)>=0 and
         np.allclose(np.percentile(ms,[50,95]),o['worker_ms_p50_p95'],rtol=1e-12,atol=0.),'worker timings')
    term=body['process']['terminal']
    need(term['horizon']==TICKS and term['goal_maintained']==body['endpoint']['predicates'][job['goal']]
         and body['endpoint']['language'] is None and body['process']['quality'] is not None,'outcome mismatch')
    need(term['followed']==(first is not None and first+20<=TICKS) and
         (type(term['strict20']) is bool if term['followed'] else term['strict20'] is None),'wrong opportunity')
    return row


def replay(folder):
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='','no CUDA for replay')
    row=read(folder/'primary.json.gz')
    job=row['job']
    need(job==locked()['jobs'][job['slot']] and folder.name==job['key'],'wrong replay job')
    phys,detail=cpu_run(folder/'independent',context(job),commands(row['actions']))
    need(encode(phys)==encode(row['physical']) and encode(detail)==encode(row['detail']),'physics or measurement mismatch')
    save(folder/'replay.json',replay_token(row))


def execute(root,job,client,egl):
    folder=root/job['key']
    folder.mkdir()
    save(folder/'attempt.json',job)
    t=context(job)
    env=base.sim.handover_from(t,folder,egl,base.camera())
    try:
        a,physical,detail,online=episode(env,t,TICKS,client=client,physics_start=START,capture_until=LAST)
    finally:
        env.close()
        del env
        gc.collect()
    row=pack(job,a,physical,detail,online,locked())
    store(folder/'primary.json.gz',row)
    print('PHYSICAL',job['slot'],job['key'],flush=True)
    return folder


def pack(job,a,physical,detail,online,schedule):
    ms=online.pop('worker_ms')
    online['worker_ms_p50_p95']=np.percentile(ms,[50,95]).tolist()
    clock=detail.pop('clock')
    # A local monotonic origin is unnecessary in public evidence.
    offset=clock['wall_ns'][0]
    clock['wall_ns']=[x-offset for x in clock['wall_ns']]
    for k in ('requests_ns','blocked_ns'):
        clock[k]=[[a-offset,b-offset] for a,b in clock[k]]
    return dict(job=job,actions=a.tolist(),physical=physical,detail=detail,online=online,
                worker_ms=ms,timebase=clock,plan=sha(encode(schedule)))


def start_replay(folder, entry=__file__):
    cp=dict(os.environ,CUDA_VISIBLE_DEVICES='')
    for name in ('MUJOCO_EGL_DEVICE_ID','ATLAS_POLICY_DEVICE','ATLAS_TBD','ATLAS_QWEN','ATLAS_TBD_SOURCE'):
        cp.pop(name,None)
    return subprocess.Popen([sys.executable,str(Path(entry).resolve()),'--replay',str(folder)],env=cp)


def finish(folder,controls,worker):
    need(worker.wait(timeout=240)==0,'independent replay failed')
    row=read(folder/'primary.json.gz')
    job=row['job']
    ref=controls['rows'][job['reference_index']]
    row.update(replay=json.loads((folder/'replay.json').read_bytes()),effect=effect(ref,row))
    check(row,locked()['jobs'][job['slot']],ref)
    store(folder/'verified.json.gz',row)
    print('VERIFIED',job['slot'],job['mode'],row['effect'],flush=True)
    return row


def verified(root,controls):
    records=[]
    for job in locked()['jobs']:
        folder=root/job['key']
        if not folder.exists():
            continue
        need(job['slot']==len(records) and (folder/'verified.json.gz').is_file(),'unsettled attempt: inspect before resume')
        row=read(folder/'verified.json.gz')
        records.append(check(row,job,controls['rows'][job['reference_index']]))
    return records


def development_gate(rows):
    need(len(rows)>=8 and all(r['job']['init']==1 for r in rows[:8]), 'incomplete development panel')
    need({r['job']['mode'] for r in rows[:8] if r['effect']['status']=='eligible'}==set(MODES),
         'no measured delivery for a fault mode')


def run(args):
    import fcntl
    controls=control_ledger()
    root=args.run.resolve()
    root.mkdir(parents=True,exist_ok=args.resume)
    with (root/'run.lock').open('a') as fd:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if args.resume:
            need(json.loads((root/'plan.json').read_bytes())==locked(),'plan mismatch')
        else:
            save(root/'plan.json',locked())
        rows=verified(root,controls)
        if len(rows)>=args.stop:
            print('already complete; no policy loaded')
            return
        run_dir=root/('attempt-'+str(len(rows)))
        run_dir.mkdir()
        need(configure(run_dir)==prior()['stack'],'simulator mismatch')
        path=base.gate.NATIVE.entry
        with base.sim.exclusive_device(args.gpu) as egl,base.sim.policy_worker(path,args.worker_python,args.dependencies) as client:
            base.gate.handshake(client.info,path.read_bytes(),base.gate.NATIVE)
            client.smoke_check()
            save(run_dir/'gate.json',dict(manifest=client.info,plan_sha256=sha(encode(locked())),first_slot=len(rows)))
            print('WARMUP VERIFIED',len(rows),flush=True)
            pending=None
            try:
                for job in locked()['jobs'][len(rows):args.stop]:
                    if job['slot']==8:
                        if pending is not None:
                            rows.append(finish(*pending))
                            pending=None
                        development_gate(rows)
                        print('DEVELOPMENT GATE PASSED',flush=True)
                    print('BEGIN',job['slot'],job['mode'],flush=True)
                    folder=execute(root,job,client,egl)
                    if pending is not None:
                        rows.append(finish(*pending))
                    pending=(folder,controls,start_replay(folder))
                if pending is not None:
                    rows.append(finish(*pending))
                    pending=None
            finally:
                if pending is not None:
                    pending[-1].wait(timeout=240)
        development_gate(rows)
        need(len(rows)==args.stop,'unfinished dispatch')
        print('VERIFIED TOTAL',len(rows),flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    choice=ap.add_mutually_exclusive_group(required=True)
    choice.add_argument('--run',type=Path)
    choice.add_argument('--replay',type=Path)
    ap.add_argument('--worker-python',type=Path)
    ap.add_argument('--dependencies')
    ap.add_argument('--gpu',type=int)
    ap.add_argument('--stop',type=int,choices=(8,40),default=8)
    ap.add_argument('--resume',action='store_true')
    a=ap.parse_args()
    if a.replay:
        replay(a.replay)
    else:
        run(a)
