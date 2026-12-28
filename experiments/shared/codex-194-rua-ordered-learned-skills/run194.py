"""Live delegated 280+280 control. Reproduce the entire trajectory in a separate CPU process."""
from __future__ import annotations

import argparse
import gc
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

import plan194 as plan
from plan194 import bank, branch, encode, host, need, read, save, sha
from check194 import check, matched, prefix
from run174 import admission, base, clock_report, configure, exclusive, gate, prior, verify_assets
import vla_diag_atlas_session as sim


def control(env,trial,client,parts,path):
    e = env.env
    client.reset()
    raw = e._get_observations()
    keys = sim.channels(client.spec)
    need(client.spec['uses_language'] and len(keys)==5 and client.spec['native_replan_horizon']==10,
         'not the registered policy inputs')
    objects = [bank.inst(trial.scene.assignments(g)[0][0]) for g in sim.ATOMS]
    bid = e.obj_body_id[objects[0]]
    j2 = int(e.robots[0]._ref_joint_pos_indexes[1])
    states,positions,joints,trace,window,views = [],[],[],[],[],[]

    def capture(obs):
        # Copy the two raw policy buffers only. No extra simulator read, overlay or later pose edit.
        rgb = [np.asarray(obs[k]) for k in keys[:2]]
        need(all(a.shape==(256,256,3) and a.dtype==np.uint8 and np.std(a)>1 for a in rgb),'bad observation')
        views.append([sha(a.tobytes()) for a in rgb])
        with (path/f'{len(states)}.rgb').open('xb') as f:
            f.write(np.stack(rgb).tobytes())

    capture(raw)
    rec = sim.TransferRecorder(env,trial.scene_id,trial.goal,560)

    def predict(obs,text):
        view = {k:obs[k] for k in keys}
        view['instruction'] = text
        stamp = sha(gate.packet(view,client.spec))
        commands,_ = rec.clock.synchronous(client.predict,view)
        return stamp,commands

    def step(u):
        grip = float(u[-1])
        obs,_,_,_ = e.step(u)
        sim.check_sim_healthy(env)
        states.append(sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes()))
        if len(states)<=20:
            positions.append(rec.d.xpos[bid].copy().tolist())
            joints.append(float(rec.d.qpos[j2]))
        codes = sim.atom_codes(env,rec,trial.scene)
        if len(states)>550:
            window.append(codes)
        rec.tick(grip)
        trace.append([c+4*int(o in rec.fingers[-1]) for c,o in zip(codes,objects,strict=True)])
        if len(states) in (280,560):
            capture(obs)
        return obs

    tape,wire = host.execute(trial.prompt,[a['prompt'] for a in parts],raw,step,predict)
    process = rec.finish()
    measured = process.pop('clock')
    physical = dict(process=process,endpoint=sim.terminal_readout(window,None),pretrigger=None,
                    commands_sha256=host.digest(tape),states_sha256=sha(encode(states)),end=states[-1],actuation=None,
                    dual=dict(atoms={k:''.join(map(str,col)) for k,col in zip(sim.ATOMS,zip(*trace,strict=True),strict=True)},
                              prefix12=host.digest(tape[:12])))
    private = dict(states=states,j2_rad=joints,xyz=positions,clock=rec.clock.fields())
    return tape,dict(physical=physical,wire=wire,clock=measured,private=private,views=views,prefix=prefix(tape,states))


def replay(root,i):
    trial,h,parts,ticket = branch(i)
    path = root/ticket['key']
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and not os.environ.get('ATLAS_POLICY_DEVICE') and
         not os.environ.get('ATLAS_MOLMO') and read(path/'attempt.json')==ticket,'incorrect CPU environment')
    save(path/'replay.lock',ticket['key'])
    tape = np.load(path/'actions.npy',allow_pickle=False)
    env = admission.handover(trial,path,None,h)
    try:
        actions,physical,detail,online = sim.episode(env,trial,560,replay=tape)
    finally:
        env.close()
    primary = read(path/'primary.json')
    stamps = primary['private'].pop('clock')
    clock = clock_report(stamps,560,physical['process']['terminal']['strict_first'])
    need(online is None and actions.tobytes()==tape.tobytes() and len(detail['states'])==560 and
         encode(primary['private'])==encode(detail) and encode(primary['physical'])==encode(physical) and
         encode(primary['clock'])==encode(clock) and prefix(tape,detail['states'])==primary['prefix'],
         'independent CPU trajectory mismatch')
    need(stamps['requests_ns']==stamps['blocked_ns'],'nonblocking request')
    host.verify(primary['wire'],[a['prompt'] for a in parts])
    for q,(a,b) in zip(primary['wire']['queries'],stamps['requests_ns'],strict=True):
        t = q['frame']
        need(stamps['wall_ns'][t]<=a<b<=stamps['wall_ns'][t+1] and q['applied']==host.digest(tape[t:t+10]),
             'unbilled or mismatched command')
    save(path/'replay.json',dict(key=ticket['key'],digest=sha(encode(physical))))


def inspect(root,i):
    ticket = branch(i)[3]
    path = root/ticket['key']
    d = read(path/'receipt.json')
    check(i,d)
    need(read(path/'attempt.json')==ticket and read(path/'replay.lock')==ticket['key'] and
         read(path/'replay.json')==dict(key=ticket['key'],digest=d['replay']),'missing original or CPU receipt')
    for t,pins in zip((0,280,560),d['views'],strict=True):
        raw = (path/f'{t}.rgb').read_bytes()
        need(len(raw)==393216 and [sha(raw[:196608]),sha(raw[196608:])]==pins,'changed sensor archive')
    return d


def run_one(root,i,client,gpu,egl):
    trial,h,parts,ticket = branch(i)
    need(exclusive(client,gpu),'shared device before issue')
    path = root/ticket['key']
    path.mkdir()
    save(path/'attempt.json',ticket)
    env = admission.handover(trial,path,egl,h)
    try:
        tape,doc = control(env,trial,client,parts,path)
    finally:
        env.close()
        del env
        gc.collect()
    with (path/'actions.npy').open('xb') as f:
        np.save(f,tape,allow_pickle=False)
    save(path/'primary.json',doc)
    child = dict(os.environ,CUDA_VISIBLE_DEVICES='')
    for k in ('MUJOCO_EGL_DEVICE_ID','ATLAS_POLICY_DEVICE','ATLAS_MOLMO'):
        child.pop(k,None)
    subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'--replay',str(root),'--slot',str(i)],
                   env=child,check=True,timeout=240)
    doc.pop('private')
    doc.update(ticket=ticket,exclusive_at_end=exclusive(client,gpu),replay=sha(encode(doc['physical'])))
    save(path/'receipt.json',doc)
    flags = check(i,inspect(root,i))
    print('VERIFIED',i,doc['replay'],flags,flush=True)
    need(flags['prefix_match'],'first 280 differ from the control; stop for review')


def authorize(root,s,pilot):
    ids = plan.slots(s)
    if s<0:
        need(pilot is None and not root.exists(),'pilot already issued')
        root.mkdir()
    else:
        docs = [inspect(root,i) for i in plan.slots(-1)]
        need(pilot==sha(encode(docs))==read(root/'session--1/complete.json') and
             all(v['prefix_match'] for v in matched(0,docs).values()),'unconfirmed pilot')
    need(all(not (root/branch(i)[3]['key']).exists() for i in ids),'reserved or pending arm')
    session = root/f'session-{s}'
    session.mkdir()
    save(session/'assigned.json',dict(roster=plan.locked()[1],slots=ids))
    return session,ids


def run(args):
    root = args.run.resolve()
    session,ids = authorize(root,args.shard,args.pilot)
    need(configure(session)==prior()['stack'] and verify_assets()==124,'stack or asset drift')
    with base.sim.exclusive_device(args.gpu) as egl, \
         base.sim.policy_worker(gate.ENTRY,args.worker_python,args.dependencies) as client:
        profile = gate.profile(client,args.gpu)
        save(session/'synthetic.json',profile)
        need(sha(encode(profile))==plan.first.PROFILE,'different response layer')
        print('PROFILE',plan.first.PROFILE,flush=True)
        for i in ids:
            run_one(root,i,client,args.gpu,egl)
            if i%2:
                matched(i//2,[inspect(root,k) for k in (i-1,i)])
    docs = [inspect(root,i) for i in ids]
    save(session/'receipts.json',docs)
    pin = sha(encode(docs))
    save(session/'complete.json',pin)
    print('SEALED',args.shard,len(ids),pin,flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run',type=Path)
    mode.add_argument('--replay',type=Path)
    ap.add_argument('--slot',type=int)
    ap.add_argument('--gpu',type=int)
    ap.add_argument('--shard',type=int,choices=range(-1,4))
    ap.add_argument('--pilot')
    ap.add_argument('--worker-python',type=Path)
    ap.add_argument('--dependencies')
    args = ap.parse_args()
    if args.replay:
        replay(args.replay.resolve(),args.slot)
    else:
        need(args.gpu is not None and args.worker_python and args.dependencies,'missing worker')
        run(args)
