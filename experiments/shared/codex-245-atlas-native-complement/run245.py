"""Native complementary requests. Execution requires a separate, versioned release file."""
import argparse
import gc
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

from runtime245 import (AUDIT, DEVICE, HERE, PLAN, POLICIES, SHARDS, STEPS, branch, check, compare_inputs,
                        control, encode, ids, judge, locked, metrics, native, need, pin, read, save, scoring,
                        sha, sim, valid_hash, verify_streams)
from vla_diag import encode as wire
from vla_diag_atlas_device import exclusive_device


def handover(scene,record,slot,folder,egl):
    task = record['task']
    row = locked()['rows'][slot]
    expected = row['expected']
    need(row['request']==task['request_id'] and row['scene']==scene.id,'different scheduled goal')
    path,seed = native.admission.task_file(scene,0,task['goal'],folder,existing=egl is None)
    need(sha(path.read_bytes())==expected['bddl'] and seed==expected['seed'],'different file or seed')
    cam = native.admission.camera
    cam.seed(seed)
    env = cam.make_deterministic_env(str(path),use_camera=egl is not None,gpu_id=0 if egl is None else egl)
    try:
        reset = cam.observe(env,scene,seed)
        need(cam.passed(reset) and all(reset[k]==expected[k] for k in ('trace','end')) and
             abs(float(env.env.workspace_offset[2])-native.g.WORLD[scene.arena][2])<1e-6 and
             env.env.parsed_problem['goal_state']==task['predicates'],'start or predicate drift')
        if egl is not None:
            need(env.sim.model._model.vis.quality.offsamples==0 and
                 native.admission.pictures(env)==expected['rgb'],'different starting cameras')
        return env
    except BaseException:
        env.close()
        raise


def transport(chunks,tape,horizon):
    """Check every float32 byte up to env.step, not just the number of accepted queries."""
    calls = (STEPS+horizon-1)//horizon
    need(chunks.dtype==tape.dtype==np.float32 and tape.shape==(STEPS,7) and
         chunks.shape==(calls,horizon,7) and np.isfinite(chunks).all() and np.max(abs(chunks))<=1 and
         chunks.reshape(-1,7)[:STEPS].tobytes()==tape.tobytes(),'changed, missing or extra native commands')
    return dict(native=sha(chunks.astype('<f4',copy=False).tobytes()),
                submitted=sha(tape.astype('<f4',copy=False).tobytes()),
                used=[min(horizon,STEPS-i) for i in range(0,STEPS,horizon)])


def episode(env,scene,record,*,client=None,replay=None):
    need((client is None)!=(replay is None),'choose exactly one command source')
    if replay is None:
        keys = sim.channels(client.spec)
        need(len(keys)==5 and len(set(keys))==5 and client.spec['uses_language'],'wrong observation channels')
        h = client.spec['native_replan_horizon']
        client.reset()
        obs = env.env._get_observations()
    else:
        need(replay.shape==(STEPS,7) and replay.dtype==np.float32,'invalid tape')
    task = record['task']
    names,wanted,other = judge.bind(record)
    rec = control.Recorder(env,scene,task['goal'])
    need(rec.atoms==task['predicates'] and tuple(sim.ATOMS)==judge.ATOMS and set(names)==set(rec.bodies),
         'monitor does not match request')
    columns = [sim.ATOMS.index(k) for k in wanted]
    states,actions,trace = [],[],[]
    calls,chunks,times,packets = [],[],[],[]
    for i in range(STEPS):
        if replay is not None:
            u = replay[i].copy()
        else:
            if i%h==0:
                packet = {k:obs[k] for k in keys}
                packet['instruction'] = task['instruction']
                # Hash the same arrays. No extra rendering and no evaluator fields in a packet.
                packets.append(sha(wire(packet,client.spec)))
                chunk,elapsed = rec.clock.synchronous(client.predict,packet)
                need(chunk.shape==(h,7) and chunk.dtype==np.float32,'unexpected native command block')
                chunks.append(chunk.copy())
                times.append(float(elapsed))
                calls.append(i+1)
            u = chunks[-1][i%h].copy()
        need(u.shape==(7,) and u.dtype==np.float32 and np.isfinite(u).all() and np.max(abs(u))<=1,'bad action')
        actions.append(u.copy())
        obs,_,_,_ = env.env.step(u)
        sim.check_sim_healthy(env)
        states.append(sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes()))
        codes = sim.atom_codes(env,rec,scene)
        success = bool(env.env._check_success())
        rec.tick(actions[-1][-1])
        need(rec.satisfied[-1]==all(codes[j]&1 for j in columns)==success,'native and independent goals differ')
        trace.append(codes)
    tape = np.asarray(actions,dtype='<f4')
    streams = dict(atoms={k:''.join(map(str,v)) for k,v in zip(sim.ATOMS,zip(*trace,strict=True),strict=True)},
                   fingers={k:''.join(str(m.get(k,0)) for m in rec.fingers) for k in names},
                   collateral=metrics._collateral(other,rec.poses,rec.robot_touch,rec.fingers,STEPS,set(names)))
    flags = verify_streams(record,streams)
    physical = dict(commands=sha(tape.tobytes()),states=pin(states),end=states[-1],streams=streams,
                    close_segments=metrics._episodes(rec.gripper))
    fields = rec.clock.fields()
    clock = metrics.clock_report(fields,STEPS,flags['first_strict'])
    need(abs(clock['full']['sim_s']-28)<1e-7,'wrong physical duration')
    if replay is not None:
        return tape,physical,states,None
    blocks = np.stack(chunks)
    online = dict(clock=clock,query_ticks=calls,worker_ms_p50_p95=np.percentile(times,[50,95]).tolist())
    scoring.validate_online(online,h,flags['first_strict'])
    private = dict(clock=fields,worker_ms=times)
    return tape,physical,states,(blocks,private,dict(online=online,inputs=packets,chunks=transport(blocks,tape,h)))


def replay(root,name,i):
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and not any(k.startswith('ATLAS_') for k in os.environ),
         'CPU isolation required')
    scene,record,tag = branch(name,i)
    folder = root/tag['key']
    need(read(folder/'attempt.json')==tag,'not reserved')
    save(folder/'replay.lock',tag['key'])
    tape,blocks = [np.load(folder/(k+'.npy'),allow_pickle=False) for k in ('actions','chunks')]
    primary = read(folder/'primary.json')
    evidence = primary['evidence']
    h = locked()['profiles'][name]['horizon']
    need(transport(blocks,tape,h)==evidence['chunks'],'transport mismatch')
    env = handover(scene,record,i,folder,None)
    try:
        actions,x,states,none = episode(env,scene,record,replay=tape)
    finally:
        env.close()
    need(none is None and actions.tobytes()==tape.tobytes() and states==primary['states'] and
         encode(x)==encode(primary['physical']),'different commands, states or event history')
    start = verify_streams(record,x['streams'])['first_strict']
    fields = primary['private']['clock']
    times = primary['private']['worker_ms']
    online = evidence['online']
    scoring.validate_online(online,h,start)
    need(fields['blocked_ns']==fields['requests_ns'] and len(times)==len(evidence['inputs'])==len(online['query_ticks'])
         and all(fields['wall_ns'][t-1]<=a<b<=fields['wall_ns'][t] for t,(a,b) in
                 zip(online['query_ticks'],fields['requests_ns'],strict=True)) and
         np.isfinite(times).all() and min(times)>0 and np.percentile(times,[50,95]).tolist()==online['worker_ms_p50_p95']
         and pin(online['clock'])==pin(metrics.clock_report(fields,STEPS,start)),'clock mismatch')
    save(folder/'replay.json',dict(key=tag['key'],physical=pin(x),evidence=pin(evidence)))


def inspect(root,name,i):
    _,_,tag = branch(name,i)
    path = root/tag['key']
    row = read(path/'receipt.json')
    check(name,i,row)
    evidence = {k:row[k] for k in ('inputs','online','chunks')}
    need(read(path/'attempt.json')==tag and read(path/'replay.lock')==tag['key'] and
         read(path/'replay.json')==dict(key=tag['key'],physical=row['replay'],evidence=pin(evidence)),
         'missing original reservation or independent replay')
    return row


def issue(root,name,i,client,egl,gpu):
    scene,record,tag = branch(name,i)
    need(native.exclusive(client,gpu) and native.hardware(gpu)==DEVICE,'device busy or changed')
    path = root/tag['key']
    path.mkdir()
    save(path/'attempt.json',tag)
    env = handover(scene,record,i,path,egl)
    try:
        tape,x,states,(blocks,private,evidence) = episode(env,scene,record,client=client)
    finally:
        env.close()
        del env
        gc.collect()
    for k,arr in (('actions',tape),('chunks',blocks)):
        with (path/(k+'.npy')).open('xb') as stream:
            np.save(stream,arr,allow_pickle=False)
    save(path/'primary.json',dict(physical=x,states=states,private=private,evidence=evidence))
    cpu = {k:v for k,v in os.environ.items() if not k.startswith('ATLAS_') and k!='MUJOCO_EGL_DEVICE_ID'}
    cpu['CUDA_VISIBLE_DEVICES'] = ''
    subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'--replay',str(root),
                    '--policy',name,'--slot',str(i)],check=True,env=cpu,timeout=240)
    row = dict(ticket=tag,hardware=DEVICE,physical=x,replay=pin(x),exclusive_at_end=native.exclusive(client,gpu),**evidence)
    save(path/'receipt.json',row)
    need(inspect(root,name,i)==row,'receipt mismatch')
    print('VERIFIED',name,i,row['replay'],flush=True)
    return row


def assignment(name,s):
    return dict(policy=name,roster=PLAN,hardware=DEVICE,slots=ids(s))


def authorize(root,name,s,release):
    need(name in POLICIES and valid_hash(release),'unknown controller or release')
    group = 'pilot' if s==-1 else 'remaining'
    permit = read(HERE/f'grant-{group}.json')
    first = None
    if s!=-1:
        pair = {}
        for k in POLICIES:
            directory = root/k/'session--1'
            rows = [inspect(root/k,k,i) for i in ids(-1)]
            need(read(directory/'assigned.json')==assignment(k,-1) and
                 pin(read(directory/'synthetic.json'))==locked()['profiles'][k]['profile'] and
                 pin(rows)==read(directory/'complete.json')==pin(read(directory/'receipts.json')),
                 'uncertified pilot')
            pair[k] = rows
        compare_inputs(pair)
        first = pin(pair)
        need(first==pin(read(HERE/'native-pilot.json')),'different pilot receipts')
    else:
        need(not (root/name).exists() and not (HERE/'native-pilot.json').exists(),'pilot closed')
    need(pin(permit)==release and permit==dict(group=group,plan=PLAN,audit=AUDIT,device=DEVICE,pilot=first),
         'execution not released')
    todo = ids(s)
    need(not (root/name/f'session-{s}').exists() and not (HERE/f'{name}-shard{s}.json.gz').exists() and
         all(not (root/name/branch(name,i)[2]['key']).exists() for i in todo),'prior or uncertain attempt')
    return todo


def run(a):
    root = a.run.resolve()
    name = a.policy
    todo = authorize(root,name,a.shard,a.release)
    need(native.hardware(a.gpu)==DEVICE,'different device')
    directory = root/name/f'session-{a.shard}'
    directory.mkdir(parents=True)
    save(directory/'assigned.json',assignment(name,a.shard))
    profile = locked()['profiles'][name]
    need(native.g.configure(directory)==native.g.prior()['stack'] and native.g.p.verify_assets()==native.first.ASSETS,
         'asset or stack drift')
    entry,probe = ((native.gate.ENTRY,native.gate.profile) if name=='molmo' else
                   (native.base.gate.NATIVE.entry,native.second.profile))
    with exclusive_device(a.gpu) as egl, sim.policy_worker(entry,a.worker_python,a.dependencies) as client:
        test = probe(client,a.gpu)
        save(directory/'synthetic.json',test)
        need(pin(test)==profile['profile'] and client.spec['native_replan_horizon']==profile['horizon'],
             'changed policy response')
        rows = [issue(root/name,name,i,client,egl,a.gpu) for i in todo]
    save(directory/'receipts.json',rows)
    save(directory/'complete.json',pin(rows))
    print('SEALED',name,a.shard,len(rows),pin(rows),flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run',type=Path)
    mode.add_argument('--replay',type=Path)
    parser.add_argument('--policy',choices=POLICIES,required=True)
    parser.add_argument('--slot',type=int)
    parser.add_argument('--gpu',type=int)
    parser.add_argument('--worker-python',type=Path)
    parser.add_argument('--dependencies')
    parser.add_argument('--shard',type=int,choices=range(-1,SHARDS),default=-1)
    parser.add_argument('--release')
    args = parser.parse_args()
    if args.replay:
        need(args.slot is not None and args.release is None,'expected replay only')
        replay(args.replay.resolve(),args.policy,args.slot)
    else:
        need(args.gpu is not None and args.worker_python and args.dependencies and args.slot is None,'worker required')
        run(args)
