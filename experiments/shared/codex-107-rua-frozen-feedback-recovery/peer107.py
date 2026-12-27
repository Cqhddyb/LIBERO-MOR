"""Physical peer: use the same simulator, preserving old policy decisions ONLY at ticks 0 and 140."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-100-rua-atlas-8b-live'))
from physical_peer import PLAN as OLD, encode, live, need, sha

PIN = 'e59816dce04b5f78773d088cb8b536cd7943582bf247538beab84b25980edba9'


def roster():
    raw = (HERE/'freeze.json').read_bytes().replace(b'\r\n',b'\n')
    need(sha(raw)==PIN, 'roster drift')
    return json.loads(raw)


DOC = roster()
JOBS = DOC['jobs']
PROTOCOL = DOC['protocol']


class Fork(live.Case):
    def __init__(self, job):
        prior = OLD[job['index']]
        need(job['parent']==prior.key and prior.init in (0,2,3,4), 'wrong fork')
        super().__init__(prior.init, prior.item, prior.switch, prior.fault)
        self._fork_id = job['key']

    @property
    def key(self):
        return self._fork_id


PLAN = [Fork(job) for job in JOBS]
HELLO = dict(protocol=PROTOCOL, frozen=PIN, visual=live.JAW, keys=[c.key for c in PLAN])


class Decisions(live.session.Decisions):
    def __init__(self, route, job):
        super().__init__(route)
        self.job = job

    def decide(self, stage, packet, clock):
        query = sha(packet)
        need(stage == len(self.cache) and query not in self.cache, 'duplicate stage')
        if stage <= 2:
            need(query == self.job['queries'][stage], 'prefix does not match original')
        if stage < 2:
            # A lookup, never charged as a new model request. The physical clock still advances.
            reply = self.call(packet)
            live.wire.check(stage,reply)
            need(reply['query'] == query, 'wrong prefix decision')
            self.cache[query] = packet,reply
        return super().decide(stage,packet,clock)


def serve(args, channel, *, plan, jobs, hello, runner):
    def send(raw):
        channel.write(raw+b'\n')
        channel.flush()

    def receive():
        line = sys.stdin.buffer.readline(4097)
        value = json.loads(line)
        need(len(line)<=4096 and encode(value)+b'\n'==line, 'bad request')
        return value

    def route(packet):
        send(packet)
        return receive()

    plans = {i:live.programs(args.source/f'vision{i}.json',pin) for i,pin in live.source_pins().items()
             if i in {case.init for case in plan}}
    root = args.run.resolve()
    root.mkdir(parents=True)
    need(live.configure(root)==live.prior()['stack'], 'different simulation stack')
    live.sensor.software_device()
    send(encode(hello))
    while True:
        i = receive()
        if i=='end':
            return
        need(type(i) is int and 0<=i<len(plan), 'unknown case')
        agent = Decisions(route,jobs[i])
        row = live.run_one(root,i,agent=agent,plans=plans[plan[i].init],plan=plan,protocol=hello['protocol'],runner=runner)
        need(len(agent.cache)==4 and row['physical']['prefixes']['240']==jobs[i]['prefix'], 'fork mismatch')
        send(encode(row))


def main(plan, jobs, hello, runner):
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run',type=Path)
    mode.add_argument('--replay',type=Path)
    ap.add_argument('--index',type=int,choices=range(len(plan)))
    ap.add_argument('--source',type=Path)
    args = ap.parse_args()
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='', 'CPU required')
    if args.replay:
        need(args.index is not None and args.source is None, 'bad replay request')
        live.run_one(args.replay,args.index,plan=plan,protocol=hello['protocol'],runner=runner)
    else:
        with os.fdopen(os.dup(1),'wb') as stream:
            os.dup2(2,1)
            serve(args,stream,plan=plan,jobs=jobs,hello=hello,runner=runner)


if __name__=='__main__':
    main(PLAN, JOBS, HELLO, __file__)
