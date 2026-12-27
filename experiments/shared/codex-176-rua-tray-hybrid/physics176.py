"""Two-room physics peer. The legacy second-receiver enum is private to this host."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
for sub in ('codex-116-rua-live-takeover','codex-175-rua-tray-transfer'):
    sys.path.insert(0,str(HERE.parent/sub))
import motion175 as motion
import gate175 as skill
import skill175 as optics
import peer116 as sim
from peer116 import encode, live, need, pc, sensor, sha, wire

PROTOCOL = 'rua-tray-hybrid-176-v1'
CONTROLS = ('c384aad6196bd80193d348e28588bf7dc98d671136f7e44c182cb287b3af4cb9',
            'aeaef07025ac4eea7b31bf5f235488462b4b70cd3ae1721c43357f2f55ba82db')
MODEL = 'df1cccd7ffdd9d8c26c06a9d3eb0ec363602b978b881ea216535ca1b0c843c13'


def controls():
    rows = {}
    for split,dec,pin in zip(('dev','transfer'),(motion.development(),motion.transfer()),CONTROLS,strict=True):
        docs = skill.read(skill.HERE/(split+'_controls.json'),pin)
        motion.verify_panel(dec,docs)
        for d,row in zip(dec,docs,strict=True):
            j = d['job']
            need(d['key'] and not d['blocked'],'unavailable skill')
            rows[j['room'],j['init'],j['goal']] = row
    need(len(rows)==40,'unexpected fixed controls')
    return rows


FIXED = controls()
PROOF = optics.verified()


@dataclass(frozen=True)
class Case(live.Case):
    room: str
    interface: str = 'alias'

    @property
    def trial(self):
        return skill.trial(self.room,self.init,self.goal)

    @property
    def key(self):
        identity = self.trial.key(policy=sim.PIN,adapter=pc.VERSION,budget=pc.N,reset_seed=0)
        menu = [FIXED[self.room,self.init,g]['decision'] for g in skill.GOALS]
        return sha(encode([PROTOCOL,sim.PROFILE,self.interface,identity,MODEL,menu,self.order,
                           wire.UPDATES[self.switch],live.TICKS,'hold-closed-221-240' if self.fault else 'normal']))


PLAN = [Case(i,item,change,fault,room) for split in ('dev','transfer') for room in skill.ROOMS
        for i in skill.SPLITS[split] for item in (0,1) for change in (False,True) for fault in (False,True)]
HELLO = dict(protocol=PROTOCOL,keys=[c.key for c in PLAN],profile=sim.PROFILE,model=MODEL,controls=list(CONTROLS))
RANGES = ((0,4),(4,16),(16,80))


def programs(case,base,extra):
    plans = {}
    for goal in skill.GOALS:
        d = FIXED[case.room,case.init,goal]['decision']
        source = extra if d['route']=='added' else base
        p = skill.read(source/(f'{case.room}-{case.init}.json'))
        need(sha(encode(p))==d['prediction'],'unverified pose estimate')
        t = skill.trial(case.room,case.init,goal)
        plans[wire.OPTIONS[0]['ab'.index(goal[0])],wire.OPTIONS[1]['pr'.index(goal[1])]] = optics.targets(t,p)
    for x in wire.OPTIONS[0]:
        need(plans[x,'PLATE'][:7]==plans[x,'BASKET'][:7],'pickup depends on destination')
    return plans


def replay(root,i):
    case = PLAN[i]
    folder = root/case.key
    need(skill.read(folder/'lock.json')==dict(index=i,key=case.key,protocol=PROTOCOL),'unregistered replay')
    live.save(folder/'replay.lock',case.key)
    env = pc.smoke.handover_from(case.trial,folder,None,PROOF[case.room])
    try:
        physical,_ = live.episode(case,folder,env)
    finally:
        env.close()
    need(encode(physical)==encode(skill.read(folder/'primary.json')),'independent replay mismatch')
    live.save(folder/'replay.json',sha(encode(physical)))


def run_case(root,i,plans,ask):
    import mujoco as mj
    case = PLAN[i]
    folder = root/case.key
    folder.mkdir()
    live.save(folder/'lock.json',dict(index=i,key=case.key,protocol=PROTOCOL))
    skill.admission.task_file(case.trial.scene,case.init,case.goal,folder)
    env = pc.smoke.handover_from(case.trial,folder,None,PROOF[case.room])
    try:
        model = env.sim.model._model
        model.vis.quality.offsamples = 0
        with mj.Renderer(model,height=256,width=256) as renderer:
            begin = time.monotonic_ns()
            data,online,trace = sim.rollout(case,env,plans,ask,folder,renderer)
            # Continuous wall interval includes the fourth decision and local serialization.
            wall = time.monotonic_ns()-begin
    finally:
        env.close()
    live.save(folder/'primary.json',data)
    subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'--replay',str(root),'--index',str(i)],
                   check=True,timeout=180)
    pin = skill.read(folder/'replay.json')
    need(pin==sha(encode(data)),'replay mismatch')
    row = dict(key=case.key,init=case.init,goal=case.goal,switch=case.switch,fault=case.fault,
               physical=data,online=online,replay=pin)
    result = dict(row=row,control=trace,wall_ns=wall,room=case.room)
    sim.validate_route(case,result)
    live.save(folder/'receipt.json',result)
    return result


def serve(a,channel):
    def send(raw):
        channel.write(raw+b'\n')
        channel.flush()

    def receive():
        line = sys.stdin.buffer.readline(4097)
        need(line.endswith(b'\n') and len(line)<=4096,'missing or oversized reply')
        value = json.loads(line)
        need(line==encode(value)+b'\n','bad encoding')
        return value

    def ask(packet):
        send(packet)
        return receive()

    skill.verify_files(True)
    root = a.run.resolve()
    root.mkdir()
    need(live.configure(root)==live.prior()['stack'],'simulator mismatch')
    sensor.software_device()
    skill.jaw.verify_robot()
    need((a.start,a.stop) in RANGES,'invalid range')
    plans = {}
    for c in PLAN[a.start:a.stop]:
        if (c.room,c.init) not in plans:
            plans[c.room,c.init] = programs(c,a.base,a.extra)
    send(encode(dict(**HELLO,start=a.start,stop=a.stop)))
    for i in range(a.start,a.stop):
        value = receive()
        need(type(value) is int and value==i,'out-of-order execution')
        case = PLAN[i]
        send(encode(run_case(root,i,plans[case.room,case.init],ask)))
    need(receive()=='end','incomplete session')


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run',type=Path)
    mode.add_argument('--replay',type=Path)
    for name in ('base','extra'):
        ap.add_argument('--'+name,type=Path)
    for name in ('index','start','stop'):
        ap.add_argument('--'+name,type=int)
    args = ap.parse_args()
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='','CPU only')
    if args.replay:
        need(args.index in range(len(PLAN)) and args.base is args.extra is None,'invalid replay')
        replay(args.replay,args.index)
    else:
        with os.fdopen(os.dup(1),'wb') as channel:
            os.dup2(2,1)
            serve(args,channel)
