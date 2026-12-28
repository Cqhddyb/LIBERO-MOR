"""Freeze expected serial/parallel release traces from independently replayed leaves."""
from __future__ import annotations

import argparse
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'codex-150-rua-live-budget'))
import live150 as base
from live150 import bank, encode, need, r, sha, skill
import vla_diag_rua_fleet as fleet

WORKER = HERE.parent / 'codex-136-rua-interactive-tree' / 'worker136.py'
WORKER_PIN = '412172faf99083650f5eac318b295d83c0e72213e38a6afdfe9b51c838e47259'
LIMIT = 120_000_000_000
PARTS = {'pilot': range(2), 'transfer': range(2,10)}
PINS = {'pilot': 'b6d04767d770bf559d06a195a41eba545f650a9c9d981acf4619337d44d54d16',
        'transfer': '0878a5a1abd3a46a6fde40392e5104c42a327fa1588bf619f755bd9276450c4c'}


def prompt(opening):
    return ('Original instruction: Complete the supplied placement.\nUser update: No change.\n'
            f'Current gripper opening: {opening:.3f}\nInspect the gripper now. Choose RETRY or RETRACT.')


def packet(text, rgb):
    return sha(bytes.fromhex(sha(text.encode()) + ''.join(rgb)))


@lru_cache(maxsize=None)
def forecast(i):
    jobs, leaves = bank.reference()
    a, b = jobs[i:i+2]
    x, y = leaves[i:i+2]
    need(i in range(0,80,2) and a['init'] == i//16 and a['route'] == ('ap','ar','bp','br')[i//4%4]
         and a['fault'] is bool(i%4) and all(a[k] == b[k] for k in ('init','fault','route','prefixes'))
         and (a['suffix'],b['suffix']) == ('RETRACT','RETRY') and x['views'][:3] == y['views'][:3],
         'branch identity drift')
    for j, leaf in ((a,x),(b,y)):
        need(leaf['replay'] == sha(encode([leaf['physical'],[v['opening'] for v in leaf['views']]]))
             and j['key'] == leaf['physical']['key'], 'unverified independent replay')
    view = x['views'][2]
    retry = float(format(view['opening'], '.3f')) < .75
    decision = 'RETRY' if retry else 'RETRACT'
    selected = i + int(retry)
    writers = fleet.writer_plan(decision)
    trace = dict(packet=packet(prompt(view['opening']),view['rgb']), views=leaves[selected]['views'],
                 decision=decision, writers=writers, returned=[t*20 for t in range(1,15) if t != 13 or not retry],
                 **r.reference(selected))
    return trace


def spec(i):
    job = bank.reference()[0][i]
    branches = [v['key'] for v in bank.reference()[0][i:i+2]]
    return dict(key=fleet.pin([fleet.VERSION, WORKER_PIN, LIMIT, branches]), branch=i, layout=job['init'],
                route=job['route'], blocked=job['fault'], expected=fleet.pin(forecast(i)))


def schedule(part):
    need(sha(skill.raw(WORKER)) == WORKER_PIN, 'wrong fixed worker')
    return dict(schema=fleet.VERSION,limit_ns=LIMIT,waves=[dict(index=w,slots=[spec(w*8+2*k) for k in range(4)])
                                                        for w in PARTS[part]])


def locked(part):
    doc = schedule(part)
    need(fleet.pin(doc) == PINS[part] and encode(doc) == encode(fleet.read(HERE / (part+'-plan.json'))),
         'changed registration')
    return doc


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--freeze',action='store_true')
    args = parser.parse_args()
    for name in PARTS:
        if args.freeze:
            skill.save(HERE / (name+'-plan.json'),schedule(name))
        print(name, fleet.pin(schedule(name) if args.freeze else locked(name)))
