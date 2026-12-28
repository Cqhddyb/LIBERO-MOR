"""Lockstep native packing. Each eligible reset, action and replay can be issued once."""
from __future__ import annotations

import argparse
import gc
import os
from pathlib import Path
import re
import subprocess
import sys

import numpy as np

import plan222 as p
from plan222 import HERE, POLICIES, STEPS, bank, branch, encode, first, g, ids, need, pack, read, save, sha
import run191 as second
from run190 import base, exclusive, gate
import vla_diag_atlas_pack_policy as scoring
from vla_diag_atlas_pack_policy import metrics
import vla_diag_atlas_session as sim

PLAN = '8a27a5acb9ed571010edb5ca5bfa02bb0102cb234a15bfed2cfbce680c8fbf64'
admission = g.admission


def hardware(gpu):
    # Machine names, PCI identifiers and device UUIDs are never part of public evidence.
    row = subprocess.check_output(['nvidia-smi','-i',str(gpu),'--query-gpu=name,driver_version',
                                   '--format=csv,noheader'],text=True,timeout=15).strip().splitlines()
    need(len(row)==1 and len(row[0].split(', '))==2,'unresolved device class')
    return sha(encode(row[0].split(', ')))


def handover(s,j,path,egl):
    proof = j['proof']
    meta,_ = s.compile()
    need(s.id==proof['scene'] and meta['start_id']==proof['start'] and meta['seed']==proof['seed'] and
         meta['request_id']==j['request'] and meta['bddl_sha256']==j['bddl'],'unverified goal or reset')
    file,seed = admission.task_file(s,0,pack.GOAL,path,existing=egl is None)
    cam = admission.camera
    cam.seed(seed)
    env = cam.make_deterministic_env(str(file),use_camera=egl is not None,gpu_id=egl if egl is not None else 0)
    try:
        state = cam.observe(env,s,seed)
        need(cam.passed(state) and state['trace']==proof['trace'] and state['end']==proof['end'] and
             env.env.parsed_problem['goal_state']==meta['predicates'] and
             abs(float(env.env.workspace_offset[2])-proof['offset'])<1e-6,'reset or joint predicate drift')
        if egl is not None:
            need(admission.pictures(env)==proof['rgb'] and env.sim.model._model.vis.quality.offsamples==0,
                 'changed camera pair')
        return env
    except BaseException:
        env.close()
        raise


def command(client,keys,obs,prompt,clock,t,calls,ms):
    if not client.queue:
        packet = {k:obs[k] for k in keys}
        packet['instruction'] = prompt
        result,elapsed = clock.synchronous(client.predict,packet)
        client.queue.extend(result)
        calls.append(t)
        ms.append(float(elapsed))
    return client.queue.popleft().copy()


def episode(env,s,*,client=None,tape=None):
    need((client is None)!=(tape is None),'choose native or replay')
    if tape is not None:
        need(tape.shape==(STEPS,7) and tape.dtype==np.float32,'bad replay')
    else:
        keys = sim.channels(client.spec)
        need(len(keys)==5 and client.spec['uses_language'],'unexpected policy channels')
        client.reset()
        obs = env.env._get_observations()
    m,_ = s.compile()
    # Use only the entity vocabulary. Bind both actual predicates before the first tick.
    rec = metrics.TransferRecorder(env,p.controls.r.signature(s).id,'ar',STEPS)
    rec.scene_id,rec.goal,rec.atoms = s.id,pack.GOAL,m['predicates']
    calls,ms,actions,states,trace = [],[],[],[],[]
    for t in range(1,STEPS+1):
        u = (tape[t-1].copy() if tape is not None else
             command(client,keys,obs,m['instruction'],rec.clock,t,calls,ms))
        need(u.shape==(7,) and u.dtype==np.float32 and np.isfinite(u).all() and np.max(abs(u))<=1,'bad command')
        actions.append(u.copy())
        obs,_,_,_ = env.env.step(u)
        sim.check_sim_healthy(env)
        states.append(sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes()))
        codes = sim.atom_codes(env,rec,s)
        native = bool(env.env._check_success())
        rec.tick(actions[-1][-1])
        need(rec.satisfied[-1]==bool(codes[1]&codes[3]&1)==native,'joint predicate mismatch')
        trace.append(codes)
    names = set(rec.bodies)
    a,b,plate,receiver,spare = map(bank.inst,s.objects)
    need(names=={a,b,plate,receiver,spare} and tuple(sim.ATOMS)==scoring.judge.ATOMS,'incomplete monitor')
    stream = dict(atoms={k:''.join(map(str,col)) for k,col in zip(sim.ATOMS,zip(*trace,strict=True),strict=True)},
        fingers={k:''.join(str(f.get(k,0)) for f in rec.fingers) for k in sorted(names)},
        collateral=metrics._collateral({plate,spare},rec.poses,rec.robot_touch,rec.fingers,STEPS,names))
    actions = np.asarray(actions,dtype='<f4')
    physical = dict(commands=sha(actions.tobytes()),states=sha(encode(states)),end=states[-1],
                    streams=stream,close_segments=metrics._episodes(rec.gripper))
    flags = scoring.score(s.id,stream,physical['close_segments'])
    fields = rec.clock.fields()
    clock = metrics.clock_report(fields,STEPS,flags['terminal']['strict_first'])
    need(abs(clock['full']['sim_s']-28)<1e-7,'different simulation period')
    private = dict(states=states)
    online = None
    if client is not None:
        private.update(clock=fields,worker_ms=ms)
        online = dict(clock=clock,query_ticks=calls,worker_ms_p50_p95=np.percentile(ms,[50,95]).tolist())
        scoring.validate_online(online,client.spec['native_replan_horizon'],flags['terminal']['strict_first'])
    return actions,physical,private,online


def check(roster,name,i,row):
    scene,_,ticket = branch(roster,name,i)
    need(set(row)=={'ticket','hardware','exclusive_at_end','physical','online','replay'} and
         encode(ticket)==encode(row['ticket']) and row['exclusive_at_end'] is True and
         roster[1]==PLAN,'unbound request or shared device')
    x = row['physical']
    need(set(x)=={'commands','states','end','streams','close_segments'} and
         all(type(v) is str and re.fullmatch('[a-f0-9]{64}',v) for v in (row['hardware'],x['commands'],x['states'],x['end']))
         and sha(encode(x))==row['replay'],'incomplete replay digest')
    flags = scoring.score(scene.id,x['streams'],x['close_segments'])
    scoring.validate_online(row['online'],roster[0]['profiles'][name]['horizon'],flags['terminal']['strict_first'])
    return flags


def replay(root,name,i):
    plan = read(HERE/'plan.json')
    need(sha(encode(plan))==PLAN and os.environ.get('CUDA_VISIBLE_DEVICES')=='' and
         not any(k.startswith('ATLAS_') for k in os.environ),'unbound CPU process')
    s,j,ticket = branch((plan,PLAN),name,i)
    path = root/ticket['key']
    need(read(path/'attempt.json')==ticket,'missing reservation')
    save(path/'replay.lock',ticket['key'])
    tape = np.load(path/'actions.npy',allow_pickle=False)
    env = handover(s,j,path,None)
    try:
        commands,physical,private,online = episode(env,s,tape=tape)
    finally:
        env.close()
    primary = read(path/'primary.json')
    fields = primary['private'].pop('clock')
    ms = primary['private'].pop('worker_ms')
    flags = scoring.score(s.id,physical['streams'],physical['close_segments'])
    times = metrics.clock_report(fields,STEPS,flags['terminal']['strict_first'])
    ticks = primary['online']['query_ticks']
    need(len(ms)==len(ticks)==len(fields['requests_ns']) and np.isfinite(ms).all() and min(ms)>0 and
         fields['requests_ns']==fields['blocked_ns'] and
         all(fields['wall_ns'][t-1]<=a<b<=fields['wall_ns'][t] for t,(a,b) in zip(ticks,fields['requests_ns'],strict=True))
         and primary['online']['worker_ms_p50_p95']==np.percentile(ms,[50,95]).tolist(),'unverified policy time')
    need(online is None and commands.tobytes()==tape.tobytes() and encode(private)==encode(primary['private']) and
         encode(physical)==encode(primary['physical']) and encode(primary['online']['clock'])==encode(times),
         'changed commands, states, events or clock')
    save(path/'replay.json',dict(key=ticket['key'],digest=sha(encode(physical))))


def inspect(root,roster,name,i):
    _,_,tag = branch(roster,name,i)
    path = root/tag['key']
    row = read(path/'receipt.json')
    need(read(path/'attempt.json')==tag and read(path/'replay.lock')==tag['key'] and
         read(path/'replay.json')==dict(key=tag['key'],digest=row['replay']),'missing reservation or replay')
    check(roster,name,i,row)
    return row


def issue(root,roster,name,i,client,egl,gpu,device):
    s,j,tag = branch(roster,name,i)
    need(exclusive(client,gpu),'device busy before issue')
    path = root/tag['key']
    path.mkdir()
    save(path/'attempt.json',tag)
    env = handover(s,j,path,egl)
    try:
        commands,x,private,online = episode(env,s,client=client)
    finally:
        env.close()
        del env
        gc.collect()
    with (path/'actions.npy').open('xb') as f:
        np.save(f,commands,allow_pickle=False)
    save(path/'primary.json',dict(physical=x,private=private,online=online))
    cpu = {k:v for k,v in os.environ.items() if not k.startswith('ATLAS_') and k!='MUJOCO_EGL_DEVICE_ID'}
    cpu['CUDA_VISIBLE_DEVICES'] = ''
    subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'--replay',str(root),
                    '--policy',name,'--slot',str(i)],check=True,env=cpu,timeout=240)
    doc = dict(ticket=tag,physical=x,online=online,hardware=device,replay=sha(encode(x)),
               exclusive_at_end=exclusive(client,gpu))
    save(path/'receipt.json',doc)
    need(inspect(root,roster,name,i)==doc,'receipt mismatch')
    print('VERIFIED',name,i,doc['replay'],flush=True)
    return doc


def authorize(root,roster,name,shard,pilot):
    need(roster[1]==PLAN and name in POLICIES,'wrong roster')
    todo = ids(roster[0],shard)
    need(not (root/f'session-{shard}').exists() and
         all(not (root/branch(roster,name,i)[2]['key']).exists() for i in todo),'previous or uncertain issue')
    if shard<0:
        need(pilot is None and not (HERE/f'{name}-pilot.json').exists() and not root.exists(),'pilot not open')
    else:
        early = [inspect(root,roster,name,i) for i in p.PILOT]
        need(pilot==sha(encode(early))==read(root/'session--1/complete.json') and
             encode(read(root/'session--1/receipts.json'))==encode(early) and
             not (HERE/f'{name}-shard{shard}.json.gz').exists(),'unverified pilot or closed batch')
    return todo


def run(a):
    name = a.policy
    roster = p.locked()
    root = a.run.resolve()/name
    todo = authorize(root,roster,name,a.shard,a.pilot)
    folder = root/f'session-{a.shard}'
    folder.mkdir(parents=True)
    device = hardware(a.gpu)
    profile = roster[0]['profiles'][name]
    save(folder/'assigned.json',dict(plan=PLAN,policy=name,hardware=device,slots=todo))
    need(g.configure(folder)==g.prior()['stack'] and g.p.verify_assets()==first.ASSETS,'asset or stack drift')
    entry,probe = ((gate.ENTRY,gate.profile) if name=='molmo' else (base.gate.NATIVE.entry,second.profile))
    with base.sim.exclusive_device(a.gpu) as egl, sim.policy_worker(entry,a.worker_python,a.dependencies) as client:
        result = probe(client,a.gpu)
        save(folder/'synthetic.json',result)
        need(sha(encode(result))==profile['profile'] and client.spec['native_replan_horizon']==profile['horizon'],
             'worker response changed')
        print('PROFILE',name,profile['profile'],flush=True)
        rows = [issue(root,roster,name,i,client,egl,a.gpu,device) for i in todo]
    save(folder/'receipts.json',rows)
    save(folder/'complete.json',sha(encode(rows)))
    print('SEALED',name,a.shard,len(rows),sha(encode(rows)),flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run',type=Path)
    mode.add_argument('--replay',type=Path)
    ap.add_argument('--policy',choices=POLICIES,required=True)
    ap.add_argument('--slot',type=int)
    ap.add_argument('--gpu',type=int)
    ap.add_argument('--worker-python',type=Path)
    ap.add_argument('--dependencies')
    ap.add_argument('--shard',type=int,choices=range(-1,p.SHARDS),default=-1)
    ap.add_argument('--pilot')
    args = ap.parse_args()
    if args.replay:
        replay(args.replay.resolve(),args.policy,args.slot)
    else:
        need(args.gpu is not None and args.worker_python and args.dependencies and args.slot is None,'worker required')
        run(args)
