"""Four-table lockstep host. No execution without a separate panel release.

The stepping and isolated replay follow run245; the physical graph, reset check,
packet gate, ticket namespace binding and evidence verifier are tabletop-specific.
"""
import argparse
import gc
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-264-atlas-tabletop-sorting')]
import receipt310 as audit
from receipt310 import BLOCKS, PLAN, DEVICE, N as STEPS, check, locked, pin, read, require as need
import run245 as old
from runtime245 import native, sim, control, scoring, save, encode, sha, metrics
import gate264 as geometry
import vla_diag_atlas_tabletop_policy as judge
from vla_diag import EXT, WRIST, PROP, encode as wire
from vla_diag_atlas_device import exclusive_device


def branch(name,i):
    tag = audit.tag(name,i)
    r = locked()['rows'][i]
    scene = judge.tables.SCENES[r['scene']]
    task,text = scene.compile(0,r['goal'])
    judge.bind(task)
    expect = r['expected']
    need(task['request_id']==r['request'] and task['start_id']==r['start'] and scene.arena==r['arena'] and
         task['semantic_id']==r['semantic'] and task['bddl_sha256']==sha(text.encode())==expect['bddl'] and
         task['seed']==expect['seed'] and native.p.key(task,locked()['profiles'][name]['identity'])==tag['key'],
         'changed table, assignment or trial key')
    return scene,task,tag


def packet(obs,task,spec):
    keys = sim.channels(spec)
    need(keys==[EXT,WRIST,*PROP] and spec['uses_language'] is True,'unexpected observation contract')
    return dict({k:obs[k] for k in keys},instruction=task['instruction'])


def initial(env,task,spec,expected):
    """Never overwrite or force the observation cache; compare the bytes actually consumed."""
    def snapshot():
        args = packet(env.env._get_observations(),task,spec)
        rgb = {k.removesuffix('_image'):sha(args[k].tobytes()) for k in (EXT,WRIST)}
        need(rgb==expected['rgb'],'cache differs from qualified views')
        return sha(wire(args,spec))
    before = snapshot()
    direct = native.admission.pictures(env)
    after = snapshot()
    state = sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes())
    need(env.sim.model._model.vis.quality.offsamples==0 and direct==expected['rgb'] and
         before==after and state==expected['end'],'renderer, packet or simulator changed')
    return dict(reset=expected,before=before,after=after)


def handover(scene,task,i,folder,egl,spec=None):
    row = locked()['rows'][i]
    expected = row['expected']
    need(row['request']==task['request_id'] and scene.id==row['scene'] and
         (egl is None)==(spec is None),'wrong handover')
    file,seed = native.admission.task_file(scene,0,task['goal'],folder,existing=egl is None)
    need(sha(file.read_bytes())==expected['bddl'] and seed==expected['seed'],'different BDDL or seed')
    camera = native.admission.camera
    camera.seed(seed)
    env = camera.make_deterministic_env(str(file),use_camera=egl is not None,gpu_id=0 if egl is None else egl)
    try:
        x = geometry.observe(env,scene)
        need(not geometry.check(scene,x) and all(x['state'][k]==expected[k] for k in ('trace','end')) and
             env.env.parsed_problem['goal_state']==task['predicates'],'geometry, trajectory or goal drift')
        proof = initial(env,task,spec,expected) if spec is not None else None
        return env,proof
    except BaseException:
        env.close()
        raise


def episode(env,scene,task,*,client=None,replay=None,first=None):
    need((client is None)!=(replay is None) and (client is None)==(first is None),'choose one command source')
    if client is not None:
        h = client.spec['native_replan_horizon']
        client.reset()
        obs = env.env._get_observations()
    else:
        need(replay.shape==(STEPS,7) and replay.dtype==np.float32,'invalid tape')
    names,wanted,other = judge.bind(task)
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
                args = packet(obs,task,client.spec)
                packets.append(sha(wire(args,client.spec)))
                need(i or packets[0]==first['before']==first['after'],'stale first packet')
                chunk,elapsed = rec.clock.synchronous(client.predict,args)
                need(chunk.shape==(h,7) and chunk.dtype==np.float32 and np.isfinite(chunk).all()
                     and np.max(abs(chunk))<=1,'unexpected native command block')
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
    flags = judge.score(task,streams)
    physical = dict(commands=sha(tape.tobytes()),states=pin(states),end=states[-1],streams=streams,
                    close_segments=metrics._episodes(rec.gripper))
    if replay is not None:
        return tape,physical,states,None
    fields = rec.clock.fields()
    clock = metrics.clock_report(fields,STEPS,flags['first_strict'])
    need(abs(clock['full']['sim_s']-28)<1e-7,'wrong physical duration')
    blocks = np.stack(chunks)
    online = dict(clock=clock,query_ticks=calls,worker_ms_p50_p95=np.percentile(times,[50,95]).tolist())
    scoring.validate_online(online,h,flags['first_strict'])
    evidence = dict(online=online,inputs=packets,chunks=old.transport(blocks,tape,h),initial=first)
    return tape,physical,states,(blocks,dict(clock=fields,worker_ms=times),evidence)


def replay(root,name,i):
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and not any(k.startswith('ATLAS_') for k in os.environ),
         'CPU isolation required')
    scene,task,tag = branch(name,i)
    folder = root/tag['key']
    need(read(folder/'attempt.json')==tag,'not reserved')
    save(folder/'replay.lock',tag['key'])
    tape,blocks = [np.load(folder/(k+'.npy'),allow_pickle=False) for k in ('actions','chunks')]
    primary = read(folder/'primary.json')
    x = primary['physical']
    evidence = primary['evidence']
    h = BLOCKS[name]
    need(old.transport(blocks,tape,h)==evidence['chunks'],'transport mismatch')
    env,_ = handover(scene,task,i,folder,None)
    try:
        actions,y,states,none = episode(env,scene,task,replay=tape)
    finally:
        env.close()
    need(none is None and actions.tobytes()==tape.tobytes() and states==primary['states'] and
         encode(x)==encode(y),'different commands, states or event history')
    start = judge.score(task,y['streams'])['first_strict']
    fields = primary['private']['clock']
    times = primary['private']['worker_ms']
    online = evidence['online']
    scoring.validate_online(online,h,start)
    need(fields['blocked_ns']==fields['requests_ns'] and len(times)==len(evidence['inputs'])==len(online['query_ticks'])
         and all(fields['wall_ns'][t-1]<=a<b<=fields['wall_ns'][t] for t,(a,b) in
                 zip(online['query_ticks'],fields['requests_ns'],strict=True)) and
         np.isfinite(times).all() and min(times)>0 and np.percentile(times,[50,95]).tolist()==online['worker_ms_p50_p95']
         and pin(online['clock'])==pin(metrics.clock_report(fields,STEPS,start)),'clock mismatch')
    save(folder/'replay.json',dict(key=tag['key'],physical=pin(y),evidence=pin(evidence)))


def inspect(root,name,i):
    _,task,tag = branch(name,i)
    path = root/tag['key']
    row = read(path/'receipt.json')
    flags = check(name,i,row)
    evidence = {k:row[k] for k in ('inputs','online','chunks','initial')}
    need(pin(flags)==pin(judge.score(task,row['physical']['streams'])) and
         read(path/'attempt.json')==tag and read(path/'replay.lock')==tag['key'] and
         read(path/'replay.json')==dict(key=tag['key'],physical=row['replay'],evidence=pin(evidence)),
         'original reservation, independent replay or event mismatch')
    return row


def issue(root,name,i,client,egl,gpu):
    scene,task,tag = branch(name,i)
    need(native.exclusive(client,gpu) and native.hardware(gpu)==DEVICE,'device busy or changed')
    path = root/tag['key']
    path.mkdir()
    save(path/'attempt.json',tag)
    env,first = handover(scene,task,i,path,egl,client.spec)
    try:
        tape,x,states,(blocks,private,evidence) = episode(env,scene,task,client=client,first=first)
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


def assignment(name):
    return dict(policy=name,roster=PLAN,hardware=DEVICE,audit=audit.EVENTS,part='first',
                tickets=[audit.tag(name,i) for i in range(*locked()['parts']['first'])])


def authorize(root,name,release):
    need(name in BLOCKS and audit.digest(release) and not (root/name).exists() and
         not (root/name).is_symlink(),'unregistered or already attempted policy')
    need(not (HERE/f'spent-first-{name}').exists(),'policy release spent')
    permit = read(HERE/f'grant-first-{name}.json')
    need(pin(permit)==release==pin(assignment(name)),'first pair not released')
    return permit


def run(args):
    root,name = args.run.resolve(),args.policy
    permit = authorize(root,name,args.release)
    need(native.hardware(args.gpu)==DEVICE,'different device')
    # A different output directory is not permission to repeat the panel.
    (HERE/f'spent-first-{name}').mkdir(mode=0o700)
    work = root/name
    work.mkdir(parents=True,mode=0o700)
    save(work/'assigned.json',permit)
    profile = locked()['profiles'][name]
    need(native.g.configure(work)==native.g.prior()['stack'] and native.g.p.verify_assets()==native.first.ASSETS,
         'asset or stack drift')
    entry,probe = ((native.gate.ENTRY,native.gate.profile) if name=='molmo' else
                   (native.base.gate.NATIVE.entry,native.second.profile))
    with exclusive_device(args.gpu) as egl, sim.policy_worker(entry,args.worker_python,args.dependencies) as client:
        test = probe(client,args.gpu)
        save(work/'synthetic.json',test)
        need(pin(test)==profile['profile'] and client.spec['native_replan_horizon']==profile['horizon'],
             'changed policy response')
        rows = [issue(work,name,t['index'],client,egl,args.gpu) for t in permit['tickets']]
    save(work/'receipts.json',rows)
    save(work/'complete.json',pin(rows))
    print('SEALED',name,len(rows),pin(rows),flush=True)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run',type=Path)
    mode.add_argument('--replay',type=Path)
    cli.add_argument('--policy',choices=BLOCKS,required=True)
    cli.add_argument('--slot',type=int)
    cli.add_argument('--gpu',type=int)
    cli.add_argument('--worker-python',type=Path)
    cli.add_argument('--dependencies')
    cli.add_argument('--release')
    args = cli.parse_args()
    if args.replay:
        need(args.slot is not None and args.release is None,'expected replay only')
        replay(args.replay.resolve(),args.policy,args.slot)
    else:
        need(args.gpu is not None and args.worker_python and args.dependencies and args.slot is None,'worker required')
        run(args)
