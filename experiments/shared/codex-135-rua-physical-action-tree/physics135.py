"""Trusted evaluator. Read commands once, render public nodes and rejudge all four goals."""
from __future__ import annotations

import argparse
import asyncio
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-131-rua-living-hybrid'))
import physics131 as room
from physics131 import encode, live, need, pc, sensor, sha, skill, wire
from peer116 import Hybrid, command_hash, control

ROSTER = '83161793f20e773835283e1065d275747ee8ff35403e35c8dbd5980dace913be'
GOALS = ('ap','ar','bp','br')
NAMES = dict(skill='actions.npy',live='requested.npy',changed='requested.npy',fork='requests.npy')


def read_tape(job,roots):
    t = job['tape']
    candidates = [d/t['folder']/NAMES[t['kind']] for d in roots[t['kind']]]
    found = [f for f in candidates if f.is_file()]
    need(len(found)==1,'missing or ambiguous request stream')
    data = np.load(found[0],allow_pickle=False)
    need(data.dtype==np.float32 and data.shape==(280,7) and np.isfinite(data).all() and np.abs(data).max()<=1
         and command_hash(data)==t['sha256'],'unverified command source')
    return data if job['existing'] else data[:240]


def simulate(job,env,folder,tape,*,renderer=None,plans=None):
    """No renderer, host or skill on independent replay. No tape on fresh rebuild."""
    replay = renderer is None
    states,commands,requests,codes,views = [],[],[],[],[]
    raw = env.env._get_observations()
    observers = {g:pc.TransferRecorder(env,skill.SCENE.id,g,pc.N) for g in GOALS}
    rec = observers['ap']
    fault = job['fault']
    override = job['suffix']=='RETRY'

    def state():
        return sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes())

    def capture(tick):
        fingers = raw['robot0_gripper_qpos']
        opening = float(np.clip((fingers[0]-fingers[1])/.08,0.,1.))
        if replay:
            views.append(opening)
            return
        before = state()
        rgb = np.stack([sensor.observe(env,c,renderer)['color'] for c in sensor.CAMERAS])
        need(rgb.dtype==np.uint8 and rgb.shape==(2,256,256,3) and before==state(),'mutated frame or state')
        with (folder/f'{tick}.rgb').open('xb') as stream:
            stream.write(rgb.tobytes())
        views.append(dict(opening=opening,rgb=live.rgb_pins(rgb)))

    def step(u):
        nonlocal raw
        tick = len(states)+1
        need(u.dtype==np.float32 and u.shape==(7,) and np.isfinite(u).all() and np.abs(u).max()<=1,'command')
        if tick==221:
            need(requests[-1][-1]==1 and u[-1]==-1,'not an attempted release')
        requests.append(u.copy())
        v = live.actuate(u,tick,fault)
        commands.append(v.copy())
        raw,_,_,_ = env.env.step(v.copy())
        pc.check_sim_healthy(env)
        states.append(state())
        for observer in observers.values():
            observer.tick(v[-1])
        if tick>270:
            codes.append(pc.atom_codes(env,rec,skill.SCENE))
        return raw

    def prefix(n):
        return [command_hash(commands[:n]),sha(encode(states[:n]))]

    capture(0)
    if replay:
        need(tape.shape==(280,7) and tape.dtype==np.float32,'bad replay tape')
        for tick,row in enumerate(tape,1):
            step(row)
            if tick in live.TICKS:
                capture(tick)
    else:
        host = Hybrid('fixed skill route',raw,step,budget=pc.N)
        history = job['tools']+[job['suffix']]
        for stage,end in enumerate(live.TICKS[1:]):
            if stage==2:
                need(host.tick==240 and all(job['prefixes'][str(k)]==prefix(k) for k in (140,220,240)),
                     'unmatched physical history')
                if override:
                    control.takeover(host,list(control.OPEN))
            start = host.tick
            with host.delegate(end-start,frame=start) as lease:
                if tape is not None and end<=len(tape):
                    for k in range(start,end,20):
                        host.submit(tape[k:k+20].tolist(),frame=k,lease=lease)
                else:
                    need(plans is not None,'no servo for missing suffix')
                    def write(u):
                        host.submit([u.tolist()],frame=host.tick,lease=lease)
                        return raw
                    targets = live.segment(plans,history[:stage+1],[],rec.gripper[-1] if stage else -1)
                    if stage==2 and override:
                        targets = targets[1:]
                    servo = pc.Exam('fixed motion',raw,write,budget=pc.N,rgb=False)
                    asyncio.run(live.execute(servo,targets,0,[]))
            need(host.tick==end and host.events[-1]['returned'] and host.events[-1]['reason']=='completed',
                 'grant or deadline mismatch')
            capture(end)
        need(len(host.events)==3 and host.owner=='closed','incomplete hand-back')
        if tape is not None:
            need(command_hash(requests[:len(tape)])==command_hash(tape),'reused command bytes changed')
    need(len(commands)==280 and len(views)==4,'wrong horizon or observations')
    applied = np.asarray(commands,dtype='<f4')
    asked = np.asarray(requests,dtype='<f4')
    common = dict(commands=command_hash(applied),states=sha(encode(states)),requested=command_hash(asked),
                  changed=(np.flatnonzero(np.any(applied!=asked,axis=1))+1).tolist(),
                  grip_blocks=[int(x[-1]) for x in commands[19::20]],
                  held=sorted(k for k,m in rec.fingers[239].items() if m==3),
                  prefixes={str(n):prefix(n) for n in (140,220,240)},endpoint=pc.terminal_readout(codes,None))
    outcomes = {}
    for g,meter in observers.items():
        obj = live.bank.inst(skill.SCENE.assignments(g)[0][0])
        proc = meter.finish()
        need(proc.pop('clock')['full']['complete_calls']==0 and meter.fingers==rec.fingers,'observer mismatch')
        outcomes[g] = dict(process=proc,target_mask=meter.fingers[239].get(obj,0),
                           motion=pc.motion([v[:3] for v in meter.poses[obj]],meter.fingers,obj))
    physical = dict(key=job['key'],common=common,outcomes=outcomes,first_tail=command_hash(applied[240:260]),
                    requested_prefix=command_hash(asked[:240]))
    return physical,views,asked


def verify(job,p):
    u = p['common']
    need(p['key']==job['key'] and set(p['outcomes'])==set(GOALS) and u['prefixes']==job['prefixes'],
         'wrong physical identity, observers or prefix')
    if job['existing']:
        need([u['commands'],u['states']]==job['known'] and u['requested']==job['tape']['sha256'],
             'different motion on existing tape')
    direct = job['suffix']=='RETRY'
    held = 1 if job['fault'] else -1
    need((p['first_tail']==command_hash([control.OPEN]*20))==direct and
         u['grip_blocks']==[-1]*4+[1]*7+[held]+([-1] if direct else [held])*2 and
         u['changed']==(list(range(221,241)) if job['fault'] else []) and
         (u['requested']!=u['commands'])==job['fault'],'wrong override or actuation')
    endpoint = u['endpoint']
    need(endpoint==pc.terminal_readout([[int(x) for x in row] for row in zip(*endpoint['window'],strict=True)],None),
         'support window drift')
    for g,obs in p['outcomes'].items():
        target = live.bank.inst(skill.SCENE.assignments(g)[0][0])
        term = obs['process']['terminal']
        need(term['horizon']==280 and term['goal_maintained']==endpoint['predicates'][g] and
             obs['target_mask'] in (0,1,2,3) and (obs['target_mask']==3)==(target in u['held']),
             'inconsistent contact or goal')


def evaluate(root,job,index,tape=None,plans=None,*,replay=False):
    folder = root/job['key']
    t = skill.trial(job['init'],job['route'])
    if replay:
        need(skill.read(folder/'lock.json')==job and not (folder/'replay.json').exists(),'wrong replay')
        tape = np.load(folder/'requests.npy',allow_pickle=False)
    else:
        folder.mkdir()
        live.save(folder/'lock.json',job)
        skill.admission.task_file(t.scene,t.init,t.goal,folder)
    env = pc.smoke.handover_from(t,folder,None,room.PROOF)
    try:
        if replay:
            physical,openings,_ = simulate(job,env,folder,tape)
        else:
            import mujoco as mj
            model = env.sim.model._model
            model.vis.quality.offsamples = 0
            with mj.Renderer(model,height=256,width=256) as renderer:
                physical,views,asked = simulate(job,env,folder,tape,renderer=renderer,plans=plans)
        verify(job,physical)
    finally:
        env.close()
    if replay:
        expected = skill.read(folder/'primary.json')
        need(encode(expected['physical'])==encode(physical) and [v['opening'] for v in expected['views']]==openings,
             'independent replay mismatch')
        live.save(folder/'replay.json',sha(encode([physical,openings])))
        return
    primary = dict(physical=physical,views=views)
    live.save(folder/'primary.json',primary)
    with (folder/'requests.npy').open('xb') as f:
        np.save(f,asked,allow_pickle=False)
    subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),str(root),'--replay',str(index)],
                   check=True,timeout=150)
    pin = skill.read(folder/'replay.json')
    need(pin==sha(encode([physical,[v['opening'] for v in views]])),'missing replay')
    live.save(folder/'receipt.json',dict(**primary,replay=pin))
    print('verified',index,flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    for name in NAMES:
        ap.add_argument('--'+name,nargs='+',type=Path)
    for name in ('dev','transfer'):
        ap.add_argument('--'+name,type=Path)
    ap.add_argument('--pilot',type=Path,help='sealed pilot root for later groups')
    ap.add_argument('--pin',help='digest over four pilot receipts')
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--replay',type=int,choices=range(80))
    mode.add_argument('--group',type=int,choices=range(20))
    mode.add_argument('--rebuild',type=int,choices=range(20),help='fresh independent reproduction from skills')
    a = ap.parse_args()
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='','CPU only')
    jobs = skill.read(HERE/'freeze.json',ROSTER)['jobs']
    root = a.root.resolve()
    if a.replay is not None:
        need(skill.read(root/'roster.json')==ROSTER,'unregistered replay')
        return evaluate(root,jobs[a.replay],a.replay,replay=True)
    skill.verify_files(True)
    sensor.software_device()
    skill.jaw.verify_robot()
    group = a.group if a.group is not None else a.rebuild
    batch = jobs[4*group:4*group+4]
    if a.group not in (None,0):
        need(a.pilot and a.pin and a.pilot.resolve()!=root and
             sha(encode([skill.read(a.pilot/j['key']/'receipt.json') for j in jobs[:4]]))==a.pin,'unverified pilot')
    if a.rebuild is not None:
        need(not any(getattr(a,k) for k in NAMES),'cannot mix rebuild and archived commands')
        tapes = [None]*4
    else:
        tapes = [read_tape(j,vars(a)) for j in batch]
    i = batch[0]['init']
    src = a.transfer if i else a.dev
    plans = live.programs(src/f'vision{i}.json',room.ESTIMATES[i]['prediction'])
    root.mkdir()
    need(live.configure(root)==live.prior()['stack'],'stack drift')
    live.save(root/'roster.json',ROSTER)
    for offset,(job,tape) in enumerate(zip(batch,tapes,strict=True)):
        evaluate(root,job,4*group+offset,tape,plans)


if __name__=='__main__':
    main()
