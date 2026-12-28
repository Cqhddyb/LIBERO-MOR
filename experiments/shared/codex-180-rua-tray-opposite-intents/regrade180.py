"""Take only original float32 tapes, no renderer, decision worker or controller."""
import argparse
import gc
import os
from pathlib import Path

import numpy as np

from bank180 import (ACTIONS, PIN, PLAN, checked_tape, command_hash, encode, judge, live, locked,
                     need, pc, room, sha, skill, slots)


def load_pair(state,online,branches):
    streams = {}
    for arm,b in state['branches'].items():
        roots,leaf = (online,'requested.npy') if b['online'] else (branches,'requests.npy')
        paths = [x/b['key']/leaf for x in roots if (x/b['key']/leaf).is_file()]
        need(len(paths)==1 and paths[0].resolve(strict=True)==paths[0],'missing or ambiguous source')
        data = checked_tape(paths[0])
        need(command_hash(data)==b['proof']['requested'] and command_hash(data[:240])==b['proof']['asked240'],
             'different command tape')
        streams[arm] = data
    need(streams['direct'][:240].tobytes()==streams['delegate'][:240].tobytes(),'different requests before fork')
    return streams


def measure(env,c,tape):
    obj = live.bank.inst(c.trial.scene.assignments(c.goal)[0][0])
    meter = pc.TransferRecorder(env,c.trial.scene_id,c.goal,280)
    states,commands,window = [],[],[]
    for t,u in enumerate(tape,1):
        v = live.actuate(u,t,True)
        commands.append(v.copy())
        raw,_,_,_ = env.env.step(v.copy())
        pc.check_sim_healthy(env)
        states.append(sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes()))
        meter.tick(v[-1])
        if t==240:
            fingers = raw['robot0_gripper_qpos']
            opening = float(np.clip((fingers[0]-fingers[1])/.08,0.,1.))
            z = float(meter.d.xipos[meter.bodies[obj],2])
        if t>=271:
            need(v[-1] in (-1.,1.),'unexpected finger command')
            mask = meter.fingers[-1]
            window.append(dict(tick=t,grip=int(v[-1]),target_mask=mask.get(obj,0),other_finger=bool(set(mask)-{obj}),
                               delta_z=float(meter.d.xipos[meter.bodies[obj],2])-z))
    proc = meter.finish()
    need(proc.pop('clock')['full']['complete_calls']==0,'unexpected policy call')
    proof = dict(requested=command_hash(tape),commands=command_hash(commands),states=sha(encode(states)),
                 prefix=[command_hash(commands[:240]),sha(encode(states[:240]))],asked240=command_hash(tape[:240]),
                 target_mask=meter.fingers[239].get(obj,0),opening=opening,process=sha(encode(proc)),
                 strict=proc['terminal']['strict'])
    return dict(proof=proof,window=window)


def run(root,online,branches,shard,pin):
    need(__debug__ and os.environ.get('CUDA_VISIBLE_DEVICES')=='','CPU only')
    skill.verify_files(True)
    indices = slots(shard)
    if shard==-1:
        need(pin is None,'no pilot expected')
        root.mkdir()
    else:
        pilot = skill.read(root/'0'/'complete.json')
        judge(0,pilot)
        need(pin==sha(encode(pilot)),'unbound pilot')
    work = root/('shard'+str(shard))
    work.mkdir()
    need(live.configure(work)==live.prior()['stack'],'wrong CPU stack')
    skill.jaw.verify_robot()
    live.save(work/'lock.json',dict(schedule=PIN,slots=indices))
    done = []
    for i in indices:
        s = locked()['states'][i]
        c = PLAN[s['index']]
        need(c.fault and c.key==s['request'] and c.goal==s['goal'] and c.room==s['room'],'wrong requested goal')
        tapes = load_pair(s,online,branches)
        path = root/str(i)
        path.mkdir()
        live.save(path/'lock.json',s)
        answers = {}
        for arm in ACTIONS:
            trial = path/arm
            trial.mkdir()
            skill.admission.task_file(c.trial.scene,c.init,c.goal,trial)
            env = pc.smoke.handover_from(c.trial,trial,None,room.PROOF[c.room])
            try:
                answers[arm] = measure(env,c,tapes[arm])
            finally:
                env.close()
                del env
                gc.collect()
            live.save(trial/'result.json',answers[arm])
        doc = dict(slot=i,key=s['key'],actions=answers)
        judge(i,doc)
        live.save(path/'complete.json',doc)
        done.append(doc)
        print('VERIFIED',i,sha(encode(doc)),flush=True)
    digest = sha(encode(done))
    live.save(work/'complete.json',digest)
    print('SEALED',shard,len(done),digest,flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    ap.add_argument('--online',nargs='+',type=Path,required=True)
    ap.add_argument('--branches',nargs='+',type=Path,required=True)
    ap.add_argument('--shard',type=int,required=True)
    ap.add_argument('--pilot')
    a = ap.parse_args()
    run(a.root.resolve(),a.online,a.branches,a.shard,a.pilot)
