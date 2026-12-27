"""Controller-free one-shot check of a new terminal contact/height window on an old motion."""
import argparse
import os
from pathlib import Path

import numpy as np

from bank163 import ACTIONS, bank, encode, indices, judge, label, need, sha, skill, source
from physics135 import command_hash, live, pc, room


def grade(env, i, tape):
    job,_ = source(i)
    g = job['route']
    target = live.bank.inst(skill.SCENE.assignments(g)[0][0])
    observer = pc.TransferRecorder(env,skill.SCENE.id,g,280)
    states,commands,window = [],[],[]
    for tick,requested in enumerate(tape,1):
        value = live.actuate(requested,tick,True)
        commands.append(value.copy())
        obs,_,_,_ = env.env.step(value.copy())
        pc.check_sim_healthy(env)
        states.append(sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes()))
        observer.tick(value[-1])
        if tick == 240:
            fingers = obs['robot0_gripper_qpos']
            opening = float(np.clip((fingers[0]-fingers[1])/.08,0.,1.))
            z0 = float(observer.d.xipos[observer.bodies[target],2])
        if tick >= 271:
            contacts = observer.fingers[-1]
            need(value[-1] in (-1.,1.), 'nonbinary final gripper')
            window.append(dict(tick=tick,target_mask=contacts.get(target,0),other_finger=bool(set(contacts)-{target}),
                               grip=int(value[-1]),delta_z=float(observer.d.xipos[observer.bodies[target],2])-z0))
    process = observer.finish()
    need(process.pop('clock')['full']['complete_calls']==0,'unexpected policy call')
    proof = dict(requested=command_hash(tape),commands=command_hash(commands),states=sha(encode(states)),
                 prefix=[command_hash(commands[:240]),sha(encode(states[:240]))],asked240=command_hash(tape[:240]),
                 target_mask=observer.fingers[239].get(target,0),opening=opening,
                 process=sha(encode(process)),strict=process['terminal']['strict'])
    return dict(index=i,proof=proof,window=window)


def execute(root, inputs, g, pin):
    need(__debug__ and os.environ.get('CUDA_VISIBLE_DEVICES')=='','CPU only')
    skill.verify_files(True)
    spec = label(g)
    if g == 0:
        need(pin is None,'pilot must be first')
        root.mkdir()
    else:
        pilot = skill.read(root/'0'/'complete.json')
        judge(0,pilot)
        need(pin==sha(encode(pilot)), 'missing pilot commitment')
    work = root/str(g)
    work.mkdir()
    skill.save(work/'attempt.json',spec)
    need(skill.configure(work)==skill.prior()['stack'],'simulator stack changed')
    tapes = []
    for i in indices(g):
        job,leaf = source(i)
        need(bank.digest(inputs,i)==sha(encode(leaf)), 'different rebuilt leaf')
        f = inputs/f'tree{g}'/job['key']/'requests.npy'
        need(f.resolve(strict=True)==f,'unexpected command path')
        tape = np.load(f,allow_pickle=False)
        need(tape.shape==(280,7) and tape.dtype==np.float32 and np.isfinite(tape).all() and np.abs(tape).max()<=1
             and command_hash(tape)==leaf['physical']['common']['requested'],'bad command tape')
        tapes.append(tape)
    need(tapes[0][:240].tobytes()==tapes[1][:240].tobytes(),'different prefix bytes')
    case = skill.trial(spec['layout'],spec['route'])
    rows = []
    for i,action,tape in zip(indices(g),ACTIONS,tapes,strict=True):
        path = work/action
        path.mkdir()
        skill.admission.task_file(case.scene,case.init,case.goal,path)
        env = pc.smoke.handover_from(case,path,None,room.PROOF)
        try:
            row = grade(env,i,tape)
        finally:
            env.close()
        skill.save(path/'window.json',row)
        rows.append(row)
    doc = dict(label=spec,rows=rows)
    judge(g,doc)
    skill.save(work/'complete.json',doc)
    print('verified',g,sha(encode(doc)),flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    ap.add_argument('--bank',type=Path,required=True)
    ap.add_argument('--group',type=int,choices=range(20),required=True)
    ap.add_argument('--pin')
    args=ap.parse_args()
    execute(args.root.resolve(),args.bank.resolve(strict=True),args.group,args.pin)
