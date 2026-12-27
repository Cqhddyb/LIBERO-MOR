"""Living-room physics endpoint. Only the trusted host reads physical receipts."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
for name in ('codex-116-rua-live-takeover', 'codex-130-rua-stereo-transfer'):
    sys.path.insert(0, str(HERE.parent/name))
import skills130 as skill
import peer116 as sim
from peer116 import encode, live, need, pc, sensor, sha, wire

PROTOCOL = 'rua-living-hybrid-131-v1'
DEV = '4f978e871dc858dd0d93030c7e4b31db0d03b14fb28ce5cfa321de419d17b1d9'
TRANSFER = '15d77a9632d5afc6c6659641360cd57ed8a95b9d1e30896d986ac89cf946d606'


def controls():
    return [skill.verify(skill.HERE/(name+'.json'),name,pin)
            for name,pin in [('dev',DEV),('transfer',TRANSFER)]]


DEV_DOC, TRANSFER_DOC = controls()
ESTIMATES = {e['init']:e for doc in (DEV_DOC,TRANSFER_DOC) for e in doc['estimates']}
FIXED = {(r['init'],r['goal']):r for doc in (DEV_DOC,TRANSFER_DOC) for r in doc['rows']}
PROOF = skill.proof()


@dataclass(frozen=True)
class Case(live.Case):
    interface: str = 'alias'

    @property
    def trial(self):
        return skill.trial(self.init,self.goal)

    @property
    def key(self):
        base = self.trial.key(policy=sim.PIN,adapter=pc.VERSION,budget=pc.N,reset_seed=0)
        return sha(encode([sim.PROTOCOL, sim.PROFILE, self.interface, base, skill.PIN,
                           ESTIMATES[self.init]['prediction'], live.PROMPTS, self.order,
                           wire.UPDATES[self.switch], live.TICKS,
                           'hold-closed-221-240' if self.fault else 'normal']))


REGISTERED = [Case(i,item,change,fault) for i in range(5) for item in (0,1)
              for change in (False,True) for fault in (False,True)]
PLAN = [c for c in REGISTERED if ESTIMATES[c.init]['missing'] is None]
HELLO = dict(protocol=PROTOCOL,keys=[c.key for c in PLAN],profile=sim.PROFILE,
             visual=skill.PIN,gate=skill.GATE,controls=[DEV,TRANSFER])


def replay(root,i):
    case = PLAN[i]
    folder = root/case.key
    need(skill.read(folder/'lock.json') == dict(index=i,key=case.key,protocol=PROTOCOL)
         and not (folder/'replay.json').exists(), 'unregistered or duplicate replay')
    env = pc.smoke.handover_from(case.trial,folder,None,PROOF)
    try:
        physical,_ = live.episode(case,folder,env)
    finally:
        env.close()
    need(encode(physical) == encode(skill.read(folder/'primary.json')), 'independent replay mismatch')
    live.save(folder/'replay.json',sha(encode(physical)))


def run_case(root,i,plans,ask):
    import mujoco as mj
    case = PLAN[i]
    folder = root/case.key
    folder.mkdir()
    live.save(folder/'lock.json',dict(index=i,key=case.key,protocol=PROTOCOL))
    skill.admission.task_file(case.trial.scene,case.init,case.goal,folder)
    env = pc.smoke.handover_from(case.trial,folder,None,PROOF)
    try:
        model = env.sim.model._model
        model.vis.quality.offsamples = 0
        with mj.Renderer(model,height=256,width=256) as renderer:
            data,online,trace = sim.rollout(case,env,plans,ask,folder,renderer)
    finally:
        env.close()
    live.save(folder/'primary.json',data)
    subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'--replay',str(root),'--index',str(i)],
                   check=True,timeout=150)
    pin = skill.read(folder/'replay.json')
    need(pin == sha(encode(data)), 'replay mismatch')
    row = dict(key=case.key,init=case.init,goal=case.goal,switch=case.switch,fault=case.fault,
               physical=data,online=online,replay=pin)
    result = dict(row=row,control=trace)
    sim.validate_route(case,result)
    live.save(folder/'receipt.json',result)
    return result


def serve(args,channel):
    def send(raw):
        channel.write(raw+b'\n')
        channel.flush()

    def receive():
        line = sys.stdin.buffer.readline(4097)
        need(line.endswith(b'\n') and len(line)<=4096, 'missing or oversized reply')
        value = json.loads(line)
        need(line == encode(value)+b'\n', 'bad encoding')
        return value

    def ask(packet):
        send(packet)
        return receive()

    skill.verify_files(True)
    root = args.run.resolve()
    root.mkdir(parents=True)
    need(live.configure(root) == live.prior()['stack'], 'simulator mismatch')
    sensor.software_device()
    skill.jaw.verify_robot()
    need(0 <= args.start < args.stop <= len(PLAN), 'invalid range')
    sources = {i:args.dev if i == 0 else args.transfer for i in {c.init for c in PLAN[args.start:args.stop]}}
    plans = {i:live.programs(source/f'vision{i}.json',ESTIMATES[i]['prediction']) for i,source in sources.items()}
    send(encode(dict(**HELLO,start=args.start,stop=args.stop)))
    for i in range(args.start,args.stop):
        value = receive()
        need(type(value) is int and value == i, 'out-of-order execution')
        send(encode(run_case(root,i,plans[PLAN[i].init],ask)))
    need(receive() == 'end', 'incomplete session')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run',type=Path)
    mode.add_argument('--replay',type=Path)
    for name in ('dev','transfer'):
        ap.add_argument('--'+name,type=Path)
    for name in ('index','start','stop'):
        ap.add_argument('--'+name,type=int)
    args = ap.parse_args()
    need(os.environ.get('CUDA_VISIBLE_DEVICES') == '', 'CPU only')
    if args.replay:
        need(args.index in range(len(PLAN)) and args.dev is args.transfer is None, 'invalid replay')
        replay(args.replay,args.index)
    else:
        with os.fdopen(os.dup(1),'wb') as channel:
            os.dup2(2,1)
            serve(args,channel)
