"""Online Hybrid execution. Check the private trace separately with the frozen 031 replay."""
from __future__ import annotations

import argparse
import asyncio
from dataclasses import dataclass
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-100-rua-atlas-8b-live'))
from physical_peer import PIN, PLAN as PARENTS, encode, live, need, sha
from live_agent import pc, sensor, wire
import vla_diag_rua_takeover as control
from vla_diag_rua_hybrid import Frames, Hybrid, PROFILE

PROTOCOL = 'codex-116-rua-live-takeover-v1'


@dataclass(frozen=True)
class Case(live.Case):
    interface: str

    @property
    def key(self):
        return sha(encode([PROTOCOL, PROFILE, PIN, self.interface, super().key]))


def schedule():
    for i in range(0,16,2):
        for interface in (control.FORMATS if i%4==0 else control.FORMATS[::-1]):
            for parent in PARENTS[i:i+2]:
                yield Case(parent.init, parent.item, parent.switch, parent.fault, interface)


PLAN = list(schedule())
HELLO = dict(protocol=PROTOCOL,keys=[c.key for c in PLAN],visual=live.JAW, profile=PROFILE)


def command_hash(rows):
    return sha(np.asarray(rows,dtype='<f4').tobytes())


def validate_route(case, item):
    row = item['row']
    words = live.words(row)
    direct = words[2]=='RETRY' and 'INVALID' not in words[:2]
    expected = [(0,140), (140,240), (260 if direct else 240,280)]
    grants = [dict(start=a, limit=b, end=b, reason='completed', remaining=280-b,
                   returned=True, can_act=b<280) for a,b in expected]
    trace = item['control']
    need(trace['grants']==grants and trace['log']==control.placement_log(grants[1]), 'wrong control return')
    override = dict(start=240,end=260,remaining=20,writer='direct',
                    applied=command_hash([control.OPEN]*20)) if direct else None
    need(trace==dict(grants=grants, direct=override, log=control.placement_log(grants[1]),
                     interface=case.interface, owner='closed', requests=8, captures=8), 'dispatch or sensor error')
    need(row['online']['receipts']==[[k,20,k+20,260-k] for k in range(0,280,20)], 'incomplete tick ledger')
    return direct


def rollout(case, env, plans, ask, folder, renderer, *, capture_handover=False):
    t = case.trial
    target = live.bank.inst(t.scene.assignments(t.goal)[0][0])
    states, requests, commands, codes = [],[],[],[]
    history, packets, decisions, receipts = [],[],[],[]
    raw = env.env._get_observations()
    rec = pc.TransferRecorder(env,t.scene_id,t.goal,pc.N)
    interrupted = False

    def step(u):
        nonlocal raw,interrupted
        tick = len(states)+1
        requests.append(u.copy())
        if tick==221:
            interrupted = case.fault and requests[-2][-1]==1 and u[-1]==-1
        applied = live.actuate(u,tick,interrupted)
        commands.append(applied.copy())
        raw,_,_,_ = env.env.step(applied.copy())
        pc.check_sim_healthy(env)
        states.append(sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes()))
        rec.tick(applied[-1])
        if tick>pc.N-10:
            codes.append(pc.atom_codes(env,rec,t.scene))
        return raw

    frames = Frames(lambda cam:sensor.observe(env,cam,renderer)['color'],lambda t,c,p,rgb:rgb,
                    version=PROTOCOL,permissions={'public':sensor.CAMERAS})
    host = Hybrid(case.order,raw,step,budget=pc.N,frames=frames)

    def delegate(targets):
        start = host.tick
        with host.delegate(20*len(targets),frame=start) as lease:
            def write(u):
                at = host.tick
                r = host.submit([u.tolist()],frame=at,lease=lease)
                need(r==dict(start=at,end=at+1,remaining=279-at,writer='skill'), 'skill lost authority')
                return raw
            # The legacy pose servo has its own local coordinates. Only Hybrid advances physics.
            servo = pc.Exam(case.order,raw,write,budget=pc.N,rgb=False)
            blocks = []
            asyncio.run(live.execute(servo,targets,0,blocks))
            for a,n,b,_ in blocks:
                receipts.append([start+a,n,start+b,pc.N-start-b])
        need(host.tick==len(states)==start+20*len(targets) and host.events[-1]['returned'], 'missing hand-back')

    direct = None
    for stage,tick in enumerate(live.TICKS):
        begin = time.perf_counter_ns()
        need(host.tick==tick and host.owner==('closed' if stage==3 else 'direct'), 'incorrect action window')
        if stage==2:
            log = control.placement_log(host.events[-1])
        arm = pc.Exam(case.order,raw,None,budget=pc.N,rgb=False)
        feedback = asyncio.run(arm.read('view/arms')).result['robot']['right']
        rgb = np.stack([host.read(c,frame=tick,profile='public') for c in sensor.CAMERAS])
        packet = wire.pack(case.meta(history,feedback['gripper']),rgb)
        packets.append(packet)
        if capture_handover and stage==2:
            # Evaluator-only fixture reconstruction. No planner sees these checks or the replay key.
            need(len(states)==host.tick==240 and host.remaining==40 and interrupted, 'wrong handover')
            return packet,dict(prefix=[command_hash(commands),sha(encode(states))],
                               target_mask=rec.fingers[-1].get(target,0),grants=host.events,
                               captures=frames.captures,requests=frames.requests)
        if stage==3:
            start = time.perf_counter_ns()
            reply = ask(packet)
            wait = time.perf_counter_ns()-start
        else:
            reply = rec.clock.synchronous(ask,packet)
            a,b = rec.clock.requests_ns[-1]
            wait = b-a
        need(reply['query']==sha(packet) and reply['choice'] in (*wire.OPTIONS[stage],'INVALID'), 'unbound answer')
        wants_open = stage==2 and reply['choice']=='RETRY'
        if wants_open:
            need(control.decode(encode(reply['vector']).decode(),'literal')[0]=='RETRY', 'bad override')
        else:
            need(reply['vector'] is None,'unexpected direct command')
        decisions.append(dict(reply=reply,opening=feedback['gripper'],rgb=live.rgb_pins(rgb),wait_ns=wait,reused=False))
        history.append(reply['choice'])
        if stage==3:
            post_ns = time.perf_counter_ns()-begin
            break
        targets = live.segment(plans,history,feedback['pose'],rec.gripper[-1] if rec.gripper else -1)
        if wants_open and 'INVALID' not in history:
            direct = control.takeover(host,reply['vector'])
            direct['applied'] = command_hash(commands[240:260])
            receipts.append([240,20,260,20])
            targets = targets[1:]
        delegate(targets)
    need(len(states)==host.tick==pc.N,'short trajectory')
    for stage,packet in enumerate(packets):
        with (folder/f'query-{stage}.bin').open('xb') as f:
            f.write(packet)
    proc = rec.finish()
    online = dict(decisions=decisions,receipts=receipts,post_ns=post_ns,clock=proc.pop('clock'))
    live.save(folder/'clock.json',rec.clock.fields())
    live.save(folder/'online.json',online)
    for name,array in [('actions',commands),('requested',requests)]:
        with (folder/f'{name}.npy').open('xb') as f:
            np.save(f,np.asarray(array,dtype='<f4'),allow_pickle=False)
    # 031 recomputes this whole object from scratch with no renderer, policy or Hybrid.
    physical = dict(process=proc,endpoint=pc.terminal_readout(codes,None),
        motion=pc.motion([p[:3] for p in rec.poses[target]],rec.fingers,target),commands=command_hash(commands),
        states=sha(encode(states)),requested=command_hash(requests),
        changed=(np.flatnonzero(np.any(np.asarray(commands)!=requests,axis=1))+1).tolist(),
        target_mask=rec.fingers[239].get(target,0),held=sorted(k for k,m in rec.fingers[239].items() if m==3),
        grip_blocks=[int(x[-1]) for x in commands[19::20]],
        prefixes={str(k):[command_hash(commands[:k]),sha(encode(states[:k]))] for k in (140,220,240)})
    trace = dict(grants=host.events,direct=direct,log=log,interface=case.interface,owner=host.owner,
                 requests=frames.requests,captures=frames.captures)
    return physical,online,trace


def run_case(root,index,plans,ask):
    import mujoco as mj
    case = PLAN[index]
    folder = root/case.key
    folder.mkdir()
    live.save(folder/'lock.json',dict(index=index,key=case.key,protocol=PROTOCOL))
    with (folder/'episode.bddl').open('xb') as f:
        f.write(case.trial.scene.compile(case.init,case.goal)[1].encode())
    env = pc.smoke.handover(case.trial,folder,None)
    try:
        model = env.sim.model._model
        model.vis.quality.offsamples = 0
        renderer = mj.Renderer(model,height=256,width=256)
        try:
            physical,online,trace = rollout(case,env,plans,ask,folder,renderer)
        finally:
            renderer.close()
    finally:
        env.close()
    live.save(folder/'primary.json',physical)
    subprocess.run([sys.executable,str(Path(__file__).resolve()),'--replay',str(root),'--index',str(index)],
                   check=True,timeout=150)
    digest = json.loads((folder/'replay.json').read_bytes())
    need(digest==sha(encode(physical)), 'replay mismatch')
    row = dict(key=case.key,init=case.init,goal=case.goal,switch=case.switch,fault=case.fault,
               physical=physical,online=online,replay=digest)
    item = dict(row=row,control=trace)
    validate_route(case,item)
    live.save(folder/'receipt.json',item)
    return item


def serve(args,channel):
    def send(raw):
        channel.write(raw+b'\n')
        channel.flush()

    def receive():
        line = sys.stdin.buffer.readline(4097)
        need(line.endswith(b'\n') and len(line)<=4096, 'missing or oversized request')
        obj = json.loads(line)
        need(line==encode(obj)+b'\n', 'malformed request')
        return obj

    def ask(packet):
        send(packet)
        return receive()

    pins = live.source_pins()
    plans = {i:live.programs(args.source/f'vision{i}.json',pins[i]) for i in (1,0)}
    root = args.run.resolve()
    root.mkdir(parents=True)
    need(live.configure(root)==live.prior()['stack'], 'simulator mismatch')
    sensor.software_device()
    send(encode(HELLO))
    while True:
        i = receive()
        if i=='end':
            return
        need(type(i) is int and 0<=i<len(PLAN),'out of scope')
        send(encode(run_case(root,i,plans[PLAN[i].init],ask)))


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run',type=Path)
    mode.add_argument('--replay',type=Path)
    ap.add_argument('--index',type=int,choices=range(len(PLAN)))
    ap.add_argument('--source',type=Path)
    args = ap.parse_args()
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='','CPU only')
    if args.replay:
        need(args.index is not None and args.source is None, 'invalid replay')
        live.run_one(args.replay,args.index,plan=PLAN,protocol=PROTOCOL,runner=__file__)
    else:
        with os.fdopen(os.dup(1),'wb') as channel:
            os.dup2(2,1)
            serve(args,channel)
