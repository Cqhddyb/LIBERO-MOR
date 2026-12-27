"""Replay a verified prefix, exercise only an absent continuation, then replay without a controller."""
from __future__ import annotations

import argparse
import asyncio
import gc
import os
from pathlib import Path
import subprocess
import sys
import time

import numpy as np

from source179 import (HERE, OPEN, PLAN, PROTOCOL, SOURCE, Hybrid, checked_tape, command_hash, control,
                       encode, folder, live, motion_key, need, pc, room, scan, sha, skill, stream)

PIN = 'ca8ecb5b1939e62b4ef80c50d778b2ec44286a575ed86b5e4f813dd204664d56'


def schedule():
    spec = skill.read(HERE/'freeze.json',PIN)
    jobs = spec['jobs']
    need(spec['protocol']==PROTOCOL and spec['ledger']==SOURCE and spec['development']==16 and
         len({j['key'] for j in jobs})==len(jobs)==75 and all(j['key']==motion_key(j['source'],j['action'])
         for j in jobs),'changed branch ledger')
    return spec


def slots(stage):
    need(type(stage) is int and -2<=stage<=3,'unknown partition')
    return [0] if stage==-2 else list(range(1,16)) if stage==-1 else list(range(16+stage,75,4))


def grants(action):
    intervals = [(0,140),(140,240),(260 if action=='RETRY' else 240,280)]
    return [dict(start=a,end=b,limit=b,reason='completed',remaining=280-b,returned=True,can_act=b<280)
            for a,b in intervals]


def simulate(job,env,tape,plans):
    src = job['source']
    c = PLAN[src['index']]
    trial = c.trial
    raw = env.env._get_observations()
    meters = {g:pc.TransferRecorder(env,trial.scene_id,g,pc.N) for g in job['masks']}
    rec = next(iter(meters.values()))
    states,asked,applied,codes = [],[],[],[]
    override = job['action']=='RETRY'

    def step(u):
        nonlocal raw
        tick = len(asked)+1
        need(u.dtype==np.float32 and u.shape==(7,) and np.isfinite(u).all() and np.abs(u).max()<=1,'invalid command')
        if tick==221:
            need(asked[-1][-1]==1 and u[-1]==-1,'no original release')
        asked.append(u.copy())
        v = live.actuate(u,tick,c.fault)
        applied.append(v.copy())
        raw,_,_,_ = env.env.step(v.copy())
        pc.check_sim_healthy(env)
        states.append(sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes()))
        for m in meters.values():
            m.tick(v[-1])
        if tick>270:
            codes.append(pc.atom_codes(env,rec,trial.scene))
        return raw

    def prefix(n):
        return [command_hash(applied[:n]),sha(encode(states[:n]))]

    def target(g):
        return live.bank.inst(trial.scene.assignments(g)[0][0])

    accounting = None
    if plans is None:
        need(len(tape)==280,'replay requires a full tape')
        for u in tape:
            step(u)
    else:
        need(job['reuse'] is None and len(tape)==240,'only generate missing tails')
        host = Hybrid('matched release branch',raw,step,budget=pc.N)
        for start,end in ((0,140),(140,240)):
            with host.delegate(end-start,frame=start) as lease:
                for k in range(start,end,20):
                    host.submit(tape[k:k+20].tolist(),frame=k,lease=lease)
        need(host.tick==240 and host.remaining==40 and host.owner=='direct' and
             command_hash(asked)==src['requested_prefix'] and all(prefix(t)==src['prefixes'][str(t)] for t in (140,220,240))
             and all(meters[g].fingers[239].get(target(g),0)==m for g,m in job['masks'].items()),'unmatched hand-back')
        start_ns = time.monotonic_ns()
        targets = live.segment(plans,src['tools']+[job['action']],[],rec.gripper[-1])
        if override:
            control.takeover(host,list(control.OPEN))
            targets = targets[1:]
        with host.delegate(20*len(targets),frame=host.tick) as lease:
            def send(u):
                host.submit([u.tolist()],frame=host.tick,lease=lease)
                return raw
            servo = pc.Exam('fixed retreat',raw,send,budget=pc.N,rgb=False)
            asyncio.run(live.execute(servo,targets,0,[]))
        elapsed = time.monotonic_ns()-start_ns
        need(host.owner=='closed' and host.tick==280 and host.events==grants(job['action']),'wrong authority')
        accounting = dict(grants=host.events,tail_ns=elapsed)
    need(len(states)==len(asked)==len(applied)==280 and len(codes)==10,'incomplete control')
    commands = np.asarray(applied,dtype='<f4')
    requests = np.asarray(asked,dtype='<f4')
    common = dict(commands=command_hash(commands),states=sha(encode(states)),requested=command_hash(requests),
                  changed=(np.flatnonzero(np.any(commands!=requests,axis=1))+1).tolist(),
                  grip_blocks=[int(v[-1]) for v in commands[19::20]],
                  held=sorted(k for k,m in rec.fingers[239].items() if m==3),
                  prefixes={str(k):prefix(k) for k in (140,220,240)},endpoint=pc.terminal_readout(codes,None))
    outcomes = {}
    for g,m in meters.items():
        obj = target(g)
        proc = m.finish()
        need(proc.pop('clock')['full']['complete_calls']==0 and rec.fingers==m.fingers,'inconsistent observers')
        outcomes[g] = dict(process=proc,target_mask=m.fingers[239].get(obj,0),
                           motion=pc.motion([p[:3] for p in m.poses[obj]],m.fingers,obj))
    primary = dict(key=job['key'],common=common,outcomes=outcomes,requested_prefix=command_hash(requests[:240]),
                   first_tail=command_hash(commands[240:260]))
    return primary,requests,accounting


def verify(job,item):
    src = job['source']
    data,usage = item['primary'],item['accounting']
    u = data['common']
    direct = job['action']=='RETRY'
    need(set(item)=={'primary','replay','accounting'} and item['replay']==sha(encode(data)) and
         data['key']==job['key']==motion_key(src,job['action']) and set(data['outcomes'])==set(job['masks']),
         'bad replay, key or missing goal')
    if job['reuse'] is None:
        need(job['known'] is None and usage is not None and type(usage['tail_ns']) is int and usage['tail_ns']>0 and
             encode(usage)==encode(dict(grants=grants(job['action']),tail_ns=usage['tail_ns'])),'missing new tail')
    else:
        need(usage is None and stream(u)==job['known'],'rejudgment changed the motion')
    want = 1 if src['fault'] and not direct else -1
    need(data['requested_prefix']==src['requested_prefix'] and u['prefixes']==src['prefixes'] and u['held']==src['held']
         and (data['first_tail']==OPEN)==direct and u['grip_blocks']==src['grip_blocks']+[want,want] and
         u['changed']==(list(range(221,241)) if src['fault'] else []) and
         (u['requested']!=u['commands'])==src['fault'],'wrong actuation or hand-back')
    end = u['endpoint']
    need(len(end['window'])==4 and all(len(s)==10 and not set(s)-set('0123') for s in end['window']) and
         end==pc.terminal_readout([[int(x) for x in row] for row in zip(*end['window'],strict=True)],None),
         'changed support window')
    judgments = {}
    c = PLAN[src['index']]
    for goal,obs in data['outcomes'].items():
        t = skill.trial(c.room,c.init,goal)
        term = obs['process']['terminal']
        obj = live.bank.inst(t.scene.assignments(goal)[0][0])
        need(obs['target_mask']==job['masks'][goal] and (obs['target_mask']==3)==(obj in u['held']) and
             term['horizon']==280 and term['goal_maintained']==end['predicates'][goal] and
             term['strict'] is (end['predicates'][goal] and not term['terminal_contact_steps']),'wrong target or hold')
        physical = dict(**u,**obs)
        room.motion.events(t,dict(physical=physical))
        judgments[goal] = physical
    return judgments


def run_one(root,job,roots=None,plans=None):
    src = job['source']
    c = PLAN[src['index']]
    path = root/job['key']
    if roots is None:
        need(plans is None and skill.read(path/'lock.json')==job,'unregistered replay')
        live.save(path/'replay.lock',job['key'])
        tape = checked_tape(path/'requests.npy')
    else:
        old = job['reuse']
        take = c if old is None else PLAN[old]
        tape = checked_tape(folder(roots,take.key)/'requested.npy')
        need(command_hash(tape[:240])==src['requested_prefix'],'unmatched source')
        if old is None:
            need(plans is not None,'missing original skill estimates')
            tape = tape[:240]
        else:
            need(plans is None and command_hash(tape)==job['known'][0],'known stream changed')
        path.mkdir()
        live.save(path/'lock.json',job)
        skill.admission.task_file(c.trial.scene,c.init,c.goal,path)
    env = pc.smoke.handover_from(c.trial,path,None,room.PROOF[c.room])
    try:
        result,requests,info = simulate(job,env,tape,plans)
    finally:
        env.close()
        del env
        gc.collect()
    if roots is None:
        need(encode(result)==encode(skill.read(path/'primary.json')),'CPU replay mismatch')
        live.save(path/'replay.json',sha(encode(result)))
        return
    live.save(path/'primary.json',result)
    with (path/'requests.npy').open('xb') as f:
        np.save(f,requests,allow_pickle=False)
    subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),str(root),'--replay',job['key']],
                   check=True,timeout=180)
    item = dict(primary=result,replay=skill.read(path/'replay.json'),accounting=info)
    verify(job,item)
    live.save(path/'receipt.json',item)
    return item


def main(args):
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='','CPU only')
    spec = schedule()
    jobs = spec['jobs']
    root = args.root.resolve()
    if args.replay is not None:
        need(not args.source and args.base is args.extra is None and skill.read(root/'lock.json')==PIN,'replay context')
        job, = [j for j in jobs if j['key']==args.replay]
        return run_one(root,job)
    ids = slots(args.stage)
    need(args.source and args.base and args.extra and scan(args.source)==spec['pins'],'tapes not verified')
    skill.verify_files(True)
    if args.stage==-2:
        need(args.prior is None,'unexpected previous session')
    else:
        count = 1 if args.stage==-1 else 16
        sources = []
        for i,j in enumerate(jobs[:count]):
            part = root.parent/('part-2' if i==0 else 'part-1')
            item = skill.read(part/j['key']/'receipt.json')
            verify(j,item)
            sources.append(item)
        need(args.prior==sha(encode(sources)),'previous records not bound')
    need(root.name=='part'+str(args.stage),'expected unique partition root')
    root.mkdir()
    need(live.configure(root)==live.prior()['stack'],'simulator drift')
    skill.jaw.verify_robot()
    live.save(root/'lock.json',PIN)
    results = []
    for i in ids:
        j = jobs[i]
        c = PLAN[j['source']['index']]
        need((c.init==0)==(args.stage<0),'invalid split')
        plans = room.programs(c,args.base,args.extra) if j['reuse'] is None else None
        results.append(run_one(root,j,args.source,plans))
        print('VERIFIED',i,flush=True)
    digest = sha(encode(results))
    live.save(root/'complete.json',digest)
    print('SEALED',args.stage,len(ids),digest,flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--replay')
    mode.add_argument('--stage',type=int)
    ap.add_argument('--source',type=Path,nargs='+')
    ap.add_argument('--base',type=Path)
    ap.add_argument('--extra',type=Path)
    ap.add_argument('--prior')
    main(ap.parse_args())
