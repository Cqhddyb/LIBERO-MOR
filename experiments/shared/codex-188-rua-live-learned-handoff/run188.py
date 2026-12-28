"""Live learning-based control behind evaluator-owned tickets, then an independent CPU replay."""
from __future__ import annotations

import argparse
import gc
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

import plan188 as p
from plan188 import bank, encode, live, need, read, ref, save, sha
from check188 import check, matched, pairs
from run174 import admission, base, clock_report, configure, exclusive, gate, prior, verify_assets
import vla_diag_atlas_session as sim


def prefixes(tape,states):
    return {**{f'commands{t}':live.digest(tape[:t]) for t in (140,145)},
            **{f'states{t}':sha(encode(states[:t])) for t in (140,145)}}


def control(env,trial,client,job):
    client.reset()
    e = env.env
    raw = e._get_observations()
    keys = sim.channels(client.spec)
    prompt = trial.prompt
    target = bank.inst(trial.scene.assignments(trial.goal)[0][0])
    bid = e.obj_body_id[target]
    j2 = int(e.robots[0]._ref_joint_pos_indexes[1])
    rec = sim.TransferRecorder(env,trial.scene_id,trial.goal,280)
    z0 = float(rec.d.xpos[bid,2])
    states,joints,positions,window = [],[],[],[]

    def predict(obs):
        view = {k:obs[k] for k in keys}
        view['instruction'] = prompt
        stamp = sha(gate.packet(view,client.spec))
        commands,_ = rec.clock.synchronous(client.predict,view)
        return stamp,commands

    def step(action):
        grip = float(action[-1])
        obs,_,_,_ = e.step(action)
        sim.check_sim_healthy(env)
        states.append(sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes()))
        if len(states)<=20:
            positions.append(rec.d.xpos[bid].copy().tolist())
            joints.append(float(rec.d.qpos[j2]))
        if len(states)>270:
            window.append(sim.atom_codes(env,rec,trial.scene))
        rec.tick(grip)
        return obs

    tape,wire = live.execute(job['path'],job['cut'],prompt,raw,step,predict)
    process = rec.finish()
    clock = process.pop('clock')
    before = dict(touched=any(target in x for x in rec.robot_touch[:10]),
                  grasped=any(t<=10 for t in process['stable_grips'][target]),
                  lifted_30mm=bool(max(x[2]-z0 for x in positions[:10])>=.03))
    physical = dict(process=process,endpoint=sim.terminal_readout(window,None),pretrigger=before,
                    commands_sha256=live.digest(tape),states_sha256=sha(encode(states)),end=states[-1],actuation=None)
    private = dict(states=states,j2_rad=joints,xyz=positions,clock=rec.clock.fields())
    return tape,dict(physical=physical,wire=wire,clock=clock,private=private,prefix=prefixes(tape,states))


def replay(root,i):
    ticket = p.ticket(i)
    path = root/ticket['key']
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and not os.environ.get('ATLAS_POLICY_DEVICE') and
         not os.environ.get('ATLAS_MOLMO') and read(path/'attempt.json')==ticket,'not a bound CPU replay')
    save(path/'replay.lock',ticket['key'])
    job = p.locked()[0][i]
    trial,budget,_,pair,_ = ref.branch(job['source'])
    tape = np.load(path/'actions.npy',allow_pickle=False)
    env = admission.handover(trial,path,None,pair)
    try:
        actions,physical,detail,online = sim.episode(env,trial,budget,replay=tape)
    finally:
        env.close()
    primary = read(path/'primary.json')
    stamps = primary['private'].pop('clock')
    clock = clock_report(stamps,budget,physical['process']['terminal']['strict_first'])
    need(online is None and len(detail['states'])==budget and actions.tobytes()==tape.tobytes() and
         encode(primary['private'])==encode(detail) and encode(primary['physical'])==encode(physical) and
         encode(primary['clock'])==encode(clock) and prefixes(tape,detail['states'])==primary['prefix'],
         'independent physical replay mismatch')
    queries = primary['wire']['queries']
    need(stamps['requests_ns']==stamps['blocked_ns'],'nonblocking request')
    for (t,n,w),q,(a,b) in zip(live.blocks(job['path'],job['cut']),queries,stamps['requests_ns'],strict=True):
        need((q['frame'],q['count'],q['writer'])==(t,n,w) and stamps['wall_ns'][t]<=a<b<=stamps['wall_ns'][t+1]
             and q['sent']==live.digest(tape[t:t+n]),'response not charged or action changed')
    save(path/'replay.json',dict(key=ticket['key'],digest=sha(encode(physical))))


def inspect(root,i):
    tag = p.ticket(i)
    path = root/tag['key']
    need(read(path/'attempt.json')==tag and read(path/'replay.lock')==tag['key'],'unknown execution')
    d = read(path/'receipt.json')
    check(i,d)
    need(read(path/'replay.json')==dict(key=tag['key'],digest=d['replay']),'missing replay')
    return d


def run_one(root,i,client,egl,gpu):
    tag = p.ticket(i)
    j = p.locked()[0][i]
    trial,_,_,pair,_ = ref.branch(j['source'])
    path = root/tag['key']
    need(exclusive(client,gpu),'shared device before issue')
    path.mkdir()
    save(path/'attempt.json',tag)
    env = admission.handover(trial,path,egl,pair)
    try:
        tape,doc = control(env,trial,client,j)
    finally:
        env.close()
        del env
        gc.collect()
    with (path/'actions.npy').open('xb') as stream:
        np.save(stream,tape,allow_pickle=False)
    save(path/'primary.json',doc)
    cpu = dict(os.environ,CUDA_VISIBLE_DEVICES='')
    for name in ('MUJOCO_EGL_DEVICE_ID','ATLAS_POLICY_DEVICE','ATLAS_MOLMO'):
        cpu.pop(name,None)
    subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'--replay',str(root),'--slot',str(i)],
                   check=True,timeout=240,env=cpu)
    doc.pop('private')
    doc.update(ticket=tag,exclusive_at_end=exclusive(client,gpu),replay=sha(encode(doc['physical'])))
    save(path/'receipt.json',doc)
    inspect(root,i)
    print('VERIFIED',i,j['path'],j['cut'],doc['replay'],flush=True)


def run(args):
    ids = p.slots(args.shard)
    root = args.run.resolve()
    if args.shard<0:
        need(args.pilot is None,'no earlier pass allowed')
        root.mkdir()
    else:
        pilot = [inspect(root,i) for i in p.slots(-1)]
        need(args.pilot==sha(encode(pilot)) and matched(0,pilot),'pilot drift or mismatch')
    session = root/f'session-{args.shard}'
    session.mkdir()
    need(all(not (root/p.ticket(i)['key']).exists() for i in ids),'reserved action')
    save(session/'assigned.json',dict(roster=p.locked()[1],slots=ids))
    need(configure(session)==prior()['stack'] and verify_assets()==124,'runtime drift')
    with base.sim.exclusive_device(args.gpu) as egl, \
         base.sim.policy_worker(gate.ENTRY,args.worker_python,args.dependencies) as client:
        profile = gate.profile(client,args.gpu)
        save(session/'synthetic.json',profile)
        need(sha(encode(profile))==ref.PROFILE,'different response layer')
        print('PROFILE',ref.PROFILE,flush=True)
        for i in ids:
            run_one(root,i,client,egl,args.gpu)
            if i%4==3:
                print('PAIRS',i//4,pairs(i//4,[inspect(root,k) for k in range(i-3,i+1)]),flush=True)
    docs = [inspect(root,i) for i in ids]
    save(session/'receipts.json',docs)
    pin = sha(encode(docs))
    save(session/'complete.json',pin)
    print('SEALED',args.shard,len(ids),pin,flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    op = ap.add_mutually_exclusive_group(required=True)
    op.add_argument('--run',type=Path)
    op.add_argument('--replay',type=Path)
    ap.add_argument('--slot',type=int)
    ap.add_argument('--shard',type=int)
    ap.add_argument('--gpu',type=int)
    ap.add_argument('--pilot')
    ap.add_argument('--dependencies')
    ap.add_argument('--worker-python',type=Path)
    args = ap.parse_args()
    if args.replay:
        replay(args.replay.resolve(),args.slot)
    else:
        need(args.gpu is not None and args.worker_python and args.dependencies,'missing worker')
        run(args)
