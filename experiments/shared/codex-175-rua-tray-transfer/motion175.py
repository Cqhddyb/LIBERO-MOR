"""Real, forced tray motions: distinguish wire parity, hand-back and physics."""
import argparse
import asyncio
import gc
import os
from pathlib import Path
import subprocess
import sys
import time

import numpy as np

from routes175 import DEV, counts, decisions, locked
from skill175 import targets, verified
from gate175 import (HERE, admission, bank, configure, encode, jaw, need, pc, prior, read, save, sha,
                     trial, verify_files)
import live_agent as live
from vla_diag_rua_hybrid import Hybrid
from vla_diag_atlas_components import events

DEV_EXTRA = 'ca6bcc20de5416a1cc384a330a36f0c24cf68e954048c8fe195ca916546f8839'
TRANSFER = '21c0349c95087ce7d61c4f074a76e0bd79d2356501c35c24e4100e6e9b416b25'
TRANSFER_EXTRA = '4dcc0dfff4f01ad143c8a11dc31cbe4590a69631e6a9dfdd92607e3940a654c6'
BOUNDS = (0,140,240,280)


def development():
    return decisions('dev',read(HERE/'dev_vision.json',DEV),read(HERE/'dev_extra.json',DEV_EXTRA))


def transfer():
    from transfer175 import verify_dev
    verify_dev()
    return decisions('transfer',read(HERE/'transfer_vision.json',TRANSFER),
                     read(HERE/'transfer_extra.json',TRANSFER_EXTRA))


def request(d):
    j = d['job']
    return trial(j['room'],j['init'],j['goal'])


def expected():
    return [dict(start=a,limit=b,end=b,reason='completed',remaining=280-b,returned=True,can_act=b<280)
            for a,b in zip(BOUNDS,BOUNDS[1:])]


def digest(actions):
    return sha(np.asarray(actions,dtype='<f4').tobytes())


def execute(env,t,program):
    """Only the servo sees the waypoints and public arm observation; the evaluator observes motion."""
    need(np.asarray(program).shape==(14,8),'no default planner')
    obs = env.env._get_observations()
    requested,wire,applied,states,codes,receipts = [],[],[],[],[],[]
    meter = pc.TransferRecorder(env,t.scene_id,t.goal,pc.N)

    def apply(u):
        nonlocal obs
        need(u.dtype==np.float32 and u.shape==(7,) and np.isfinite(u).all() and abs(u).max()<=1,'malformed action')
        applied.append(u.copy())
        obs,_,_,_ = env.env.step(u.copy())
        pc.check_sim_healthy(env)
        states.append(sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes()))
        meter.tick(u[-1])
        if len(states)>pc.N-10:
            codes.append(pc.atom_codes(env,meter,t.scene))
        return obs

    host = Hybrid(t.prompt,obs,apply,budget=pc.N)

    def write(u):
        requested.append(u.copy())
        row = u.tolist()
        wire.append(row.copy())
        index = len(requested)-1
        answer = host.submit([row],frame=index,lease=lease)
        need(answer==dict(start=index,end=index+1,remaining=pc.N-index-1,writer='skill'),'unconfirmed write')
        return obs

    servo = pc.Exam(t.prompt,obs,write,budget=pc.N,rgb=False)
    for a,b in zip(BOUNDS,BOUNDS[1:]):
        with host.delegate(b-a,frame=a) as lease:
            asyncio.run(live.execute(servo,program[a//20:b//20],a,receipts))
        need(host.tick==b and host.events[-1]['returned'],'missed hand-back')
    need(host.owner=='closed' and host.events==expected() and len(states)==pc.N,'budget or ownership drift')
    tape = np.stack(applied)
    need(digest(requested)==digest(wire)==digest(tape),'continuous channel loss')
    process = meter.finish()
    clock = process.pop('clock')['full']
    need(abs(clock['sim_s']-14)<1e-6 and clock['complete_calls']==0,'unexpected motion clock')
    target = bank.inst(t.scene.assignments(t.goal)[0][0])
    points = [p[:3] for p in meter.poses[target]]
    physical = dict(process=process,endpoint=pc.terminal_readout(codes,None),
                    motion=pc.motion(points,meter.fingers,target),commands=digest(tape),states=sha(encode(states)),
                    prefix=[digest(tape[:140]),sha(encode(states[:140]))])
    return dict(requested=digest(requested),wire=digest(wire),grants=host.events,receipts=receipts,
                physical=physical),tape


def check(d,row):
    need(encode(row['decision'])==encode(d),'wrong slot, goal or estimate')
    if d['key'] is None:
        need(set(row)=={'decision'} and d['blocked'],'NC cannot have motion')
        return None
    t = request(d)
    need(set(row)=={'decision','motion','wall_ns','replay'} and type(row['wall_ns']) is int and row['wall_ns']>0,
         'missing control clock or replay')
    m = row['motion']
    need(set(m)=={'requested','wire','grants','receipts','physical'} and
         m['requested']==m['wire']==m['physical']['commands'] and encode(m['grants'])==encode(expected()),
         'handover or transport mismatch')
    standard = dict(init=t.init,goal=t.goal,key=d['key'],receipts=m['receipts'],physical=m['physical'],
                    replay=row['replay'])
    pc.check_row(t.init,t.goal,standard,lambda _:d['key'])
    metrics = pc.scores(standard)
    metrics.update(events(t,standard))
    term = m['physical']['process']['terminal']
    ever = metrics['ever_strict']
    need((not metrics['strict'] or ever) and term['endpoint_strict_loss'] is
         ((not metrics['strict']) if ever else None) and
         term['followed'] is (ever and term['strict_first']+20<=pc.N) and
         (type(term['strict20']) is bool if term['followed'] else term['strict20'] is None),'bad survival window')
    return dict(metrics,lost=term['endpoint_strict_loss'] is True)


def run_one(root,d,primary=None,aux=None):
    if not d['key']:
        return dict(decision=d)
    t = request(d)
    folder = root/d['key']
    if primary is None:
        need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and encode(read(folder/'lock.json'))==encode(d),
             'unbound replay')
        save(folder/'replay.lock',d['key'])
        tape = np.load(folder/'actions.npy',allow_pickle=False)
        need(tape.shape==(280,7) and tape.dtype==np.float32 and np.isfinite(tape).all(),'invalid tape')
    else:
        location = aux if d['route']=='added' else primary
        packet = read(location/(f"{d['job']['room']}-{t.init}.json"))
        need(sha(encode(packet))==d['prediction'],'changed optical estimate')
        program = targets(t,packet)
        folder.mkdir()
        save(folder/'lock.json',d)
        admission.task_file(t.scene,t.init,t.goal,folder)
    env = pc.smoke.handover_from(t,folder,None,verified()[d['job']['room']])
    try:
        if primary is None:
            actual,receipts,commands = pc.episode(env,t,tape)
            need(receipts is None and np.array_equal(tape,commands) and
                 encode(actual)==encode(read(folder/'motion.json')['physical']),'physical replay mismatch')
            save(folder/'replay.json',sha(encode(actual)))
            return
        start = time.monotonic_ns()
        motion,tape = execute(env,t,program)
        elapsed = time.monotonic_ns()-start
    finally:
        env.close()
        del env
        gc.collect()
    with (folder/'actions.npy').open('xb') as stream:
        np.save(stream,tape,allow_pickle=False)
    save(folder/'motion.json',motion)
    subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'--replay',str(root),
                    '--slot',str(d['job']['slot'])],timeout=180,check=True)
    row = dict(decision=d,motion=motion,wall_ns=elapsed,replay=read(folder/'replay.json'))
    save(folder/'receipt.json',row)
    check(d,row)
    print('VERIFIED',d['job']['slot'],d['route'],flush=True)
    return row


def verify_panel(dec,rows):
    need(len(dec)==len(rows) and len(rows) in (8,32),'incomplete panel')
    metrics = [check(d,row) for d,row in zip(dec,rows,strict=True)]
    keys = [d['key'] for d in dec if d['key']]
    need(len(keys)==len(set(keys)),'duplicate motion')
    for a,b in zip(rows[::2],rows[1::2],strict=True):
        if 'motion' in a and 'motion' in b:
            need(a['motion']['physical']['prefix']==b['motion']['physical']['prefix'],'unequal pick prefix')
    return metrics


def run(root,dec,primary,aux):
    verify_files(True)
    root.mkdir()
    need(configure(root)==prior()['stack'],'wrong stack')
    jaw.verify_robot()
    save(root/'lock.json',dict(plan=sha(encode(locked())),roster=sha(encode(dec))))
    rows = [run_one(root,d,primary,aux) for d in dec]
    verify_panel(dec,rows)
    save(root/'controls.json',rows)
    print('SEALED',counts(dec),sha(encode(rows)),flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--dev',type=Path)
    group.add_argument('--transfer',type=Path)
    group.add_argument('--replay',type=Path)
    parser.add_argument('--slot',type=int)
    parser.add_argument('--primary',type=Path)
    parser.add_argument('--aux',type=Path)
    a = parser.parse_args()
    if a.replay:
        need(a.slot in range(40),'unregistered slot')
        panel = development() if a.slot<8 else transfer()
        row = next(d for d in panel if d['job']['slot']==a.slot)
        need(row['key'] and not row['blocked'],'unavailable replay')
        run_one(a.replay.resolve(strict=True),row)
    elif a.transfer:
        run(a.transfer.resolve(),transfer(),a.primary.resolve(strict=True),a.aux.resolve(strict=True))
    else:
        run(a.dev.resolve(),development(),a.primary.resolve(strict=True),a.aux.resolve(strict=True))
