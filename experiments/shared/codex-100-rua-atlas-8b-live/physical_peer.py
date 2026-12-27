"""Atlas physics peer: one public packet per decision. Only the trusted host sees the final receipt."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'codex-031-atlas'))
import live_agent as live
from bank_audit import encode, need, sha

PROTOCOL = 'codex-100-rua-atlas-8b-live-v1'
PIN = '0c351dd01ed87e9c1b53cbc748cba10e6187ff3b'


class Case(live.Case):
    @property
    def key(self):
        # The parent key identifies the 031 comparison cell, not the active model.
        return sha(encode([PROTOCOL, PIN, super().key]))


PLAN = [Case(i, c.item, c.switch, c.fault) for i in (1,0,2,3,4) for c in live.PLAN]


def serve(args, channel):
    def send(packet):
        channel.write(packet+b'\n')
        channel.flush()

    def receive():
        line = sys.stdin.buffer.readline(4097)
        need(line.endswith(b'\n') and len(line)<=4096, 'missing or oversized decision')
        value = json.loads(line)
        need(line==encode(value)+b'\n', 'malformed decision')
        return value

    def route(packet):
        send(packet)
        return receive()

    pins = live.source_pins()
    plans = {i:live.programs(args.source/f'vision{i}.json', value) for i,value in pins.items()}
    root = args.run.resolve()
    root.mkdir(parents=True)
    need(live.configure(root)==live.prior()['stack'], 'simulator mismatch')
    live.sensor.software_device()
    send(encode(dict(protocol=PROTOCOL, keys=[c.key for c in PLAN], visual=live.JAW)))
    while True:
        i = receive()
        if i == 'end':
            return
        need(type(i) is int and 0<=i<len(PLAN), 'out of scope')
        # No cache or history crosses episode boundaries; stage is part of each query.
        agent = live.session.Decisions(route)
        row = live.run_one(root,i,agent=agent,plans=plans[PLAN[i].init],plan=PLAN,protocol=PROTOCOL,runner=__file__)
        need(len(agent.cache)==4, 'unexpected response reuse')
        send(encode(row))


if __name__ == '__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    mode=ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run',type=Path)
    mode.add_argument('--replay',type=Path)
    ap.add_argument('--index',type=int,choices=range(len(PLAN)))
    ap.add_argument('--source',type=Path)
    args=ap.parse_args()
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='', 'CPU-only peer required')
    if args.replay:
        need(args.index is not None and args.source is None, 'invalid replay')
        live.run_one(args.replay,args.index,plan=PLAN,protocol=PROTOCOL,runner=__file__)
    else:
        # Keep library logs and the no-render replay child off the data channel.
        with os.fdopen(os.dup(1),'wb') as stream:
            os.dup2(2,1)
            serve(args,stream)
