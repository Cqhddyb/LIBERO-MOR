"""One physical hold per previously observed prefix. CPU only, no sensor or policy request."""
from __future__ import annotations

import argparse
import gc
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

import plan196 as p
from plan196 import branch, check, encode, fixed, host, need, read, records, save, sha, ticket
from run194 import admission, bank, configure, prefix, prior, sim, verify_assets


def original(folder,i):
    old = records()[i]
    key = old['ticket']['key']
    d = folder/key
    need(read(d/'attempt.json')==old['ticket'] and read(d/'replay.lock')==key and
         encode(read(d/'receipt.json'))==encode(old) and read(d/'replay.json')==dict(key=key,digest=old['replay']),
         'unbound original trajectory')
    tape = np.load(d/'actions.npy',allow_pickle=False)
    for q in old['wire']['queries']:
        t = q['frame']
        need(q['applied']==host.digest(tape[t:t+10]),'incomplete native tape')
    return fixed.hold(tape,old['wire']['commands'],old['prefix']['commands'])


def control(env,t,tape):
    e = env.env
    initial = e._get_observations()
    objects = [bank.inst(t.scene.assignments(g)[0][0]) for g in sim.ATOMS]
    rec = sim.TransferRecorder(env,t.scene_id,t.goal,560)
    states,trace,window = [],[],[]

    def step(u):
        grip = float(u[-1])
        obs,_,_,_ = e.step(u)
        sim.check_sim_healthy(env)
        states.append(sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes()))
        codes = sim.atom_codes(env,rec,t.scene)
        if len(states)>550:
            window.append(codes)
        rec.tick(grip)
        trace.append([c+4*int(k in rec.fingers[-1]) for c,k in zip(codes,objects,strict=True)])
        return obs

    wire = fixed.execute(t.prompt,initial,step,tape)
    proc = rec.finish()
    span = proc.pop('clock')['full']
    need(span['complete_calls']==span['inflight_calls']==0 and span['ticks']==560 and abs(span['sim_s']-28)<1e-7,
         'unexpected request or simulation clock')
    physical = dict(process=proc,endpoint=sim.terminal_readout(window,None),pretrigger=None,actuation=None,
                    commands_sha256=wire['commands'],states_sha256=sha(encode(states)),end=states[-1],
                    dual=dict(atoms={k:''.join(map(str,col)) for k,col in zip(sim.ATOMS,zip(*trace,strict=True),strict=True)},
                              prefix12=host.digest(tape[:12])))
    return dict(wire=wire,physical=physical,prefix=prefix(tape,states))


def replay(root,i):
    t,h,_,_ = branch(i)
    tag = ticket(i)
    d = root/tag['key']
    need(read(d/'attempt.json')==tag,'foreign trial')
    save(d/'replay.lock',tag['key'])
    tape = np.load(d/'actions.npy',allow_pickle=False)
    old = records()[i]
    need(tape.shape==(560,7) and tape.dtype==np.float32 and host.digest(tape[:280])==old['prefix']['commands'] and
         not np.any(tape[280:,:6]) and tape[280:,6].tobytes()==280*tape[279,6].tobytes(), 'not a registered hold')
    env = admission.handover(t,d,None,h)
    try:
        actions,physical,detail,online = sim.episode(env,t,560,replay=tape)
    finally:
        env.close()
    doc = read(d/'primary.json')
    need(online is None and actions.tobytes()==tape.tobytes() and encode(doc['physical'])==encode(physical) and
         doc['prefix']==prefix(tape,detail['states'])==old['prefix'] and
         doc['wire']['suffix']==host.digest(tape[280:]) and doc['wire']['held_grip']==host.digest(tape[-1:,6]),
         'independent replay or first segment mismatch')
    save(d/'replay.json',dict(key=tag['key'],digest=sha(encode(physical))))


def inspect(root,i):
    tag = ticket(i)
    d = root/tag['key']
    doc = read(d/'receipt.json')
    need(read(d/'attempt.json')==tag and read(d/'replay.lock')==tag['key'] and
         read(d/'replay.json')==dict(key=tag['key'],digest=doc['replay']),'unverified hold')
    check(i,doc)
    return doc


def run_one(root,i,tape):
    tag = ticket(i)
    t,h,_,_ = branch(i)
    d = root/tag['key']
    d.mkdir()
    save(d/'attempt.json',tag)
    admission.task_file(t.scene,t.init,t.goal,d)
    env = admission.handover(t,d,None,h)
    try:
        doc = control(env,t,tape)
    finally:
        env.close()
        del env
        gc.collect()
    with (d/'actions.npy').open('xb') as f:
        np.save(f,tape,allow_pickle=False)
    save(d/'primary.json',doc)
    subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'--replay',str(root),'--slot',str(i)],
                   timeout=180,check=True)
    doc.update(ticket=tag,replay=sha(encode(doc['physical'])))
    save(d/'receipt.json',doc)
    inspect(root,i)
    print('VERIFIED',i,doc['replay'],flush=True)


def run(a):
    root = a.run.resolve()
    source = a.source.resolve(strict=True)
    need(not root.is_relative_to(source) and not source.is_relative_to(root),'overlap with original tapes')
    ids = p.slots(a.shard)
    if a.shard<0:
        need(a.pilot is None,'not a fresh control')
        root.mkdir()
    else:
        docs = [inspect(root,i) for i in p.slots(-1)]
        need(sha(encode(docs))==a.pilot==read(root/'session--1/complete.json'),'different pilot')
    session = root/f'session-{a.shard}'
    session.mkdir()
    need(configure(session)==prior()['stack'] and verify_assets()==124,'asset drift')
    need(all(not (root/ticket(i)['key']).exists() for i in ids),'previous reservation')
    tapes = {i:original(source,i) for i in ids}
    save(session/'assigned.json',dict(roster=p.locked()[1],slots=ids))
    for i in ids:
        run_one(root,i,tapes[i])
    docs = [inspect(root,i) for i in ids]
    save(session/'receipts.json',docs)
    pin = sha(encode(docs))
    save(session/'complete.json',pin)
    print('SEALED',a.shard,len(docs),pin,flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--run',type=Path)
    group.add_argument('--replay',type=Path)
    parser.add_argument('--slot',type=int)
    parser.add_argument('--shard',type=int,choices=range(-1,4))
    parser.add_argument('--pilot')
    parser.add_argument('--source',type=Path)
    args = parser.parse_args()
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and not any(os.environ.get(k) for k in
         ('ATLAS_POLICY_DEVICE','MUJOCO_EGL_DEVICE_ID','ATLAS_MOLMO')),'CPU only')
    if args.replay:
        replay(args.replay.resolve(),args.slot)
    else:
        run(args)
