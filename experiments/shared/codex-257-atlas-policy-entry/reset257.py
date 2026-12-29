"""Check the exact six-workspace native reset on CPU, without a camera or policy."""
from __future__ import annotations

import argparse
import gc
import math
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/'codex-236-atlas-native-start-kit'), str(HERE.parents[2]/'scripts')]
import verify_native as gate
from verify_native import digest, encode, load, need
import vla_diag_atlas_low as low

KIT = '4d9f7b34aef4aaa3ca81898fe29245f6f4458b402f61a39b50e492aa7424c672'
ENTRY = '48162d6b2ab8395985c1704ead661b14fd1ab8be915a4aac7592aab834b3b639'
STACK = dict(bddl='1.0.1', mujoco='3.4.0', numpy='1.24.3', robosuite='1.4.1')


def lock(folder):
    d = load((HERE/'entry.json').read_bytes())
    need(digest(encode(d)) == ENTRY and d['pilot'] == KIT, 'wrong entry')
    roster = gate.verify(folder, KIT)
    need(list(roster) == [j['request'] for j in d['smol']['jobs']] and len(roster) == 12, 'panel order')
    for i,r in enumerate(roster.values()):
        task = r['task']
        scene = resolve(r)
        compiled, text = scene.compile(task['init'], task['goal'])
        need(encode(task) == encode(compiled) and list(scene.objects) == r['objects'] and
             (folder/f'{i:04d}'/'episode.bddl').read_bytes() == text.encode(), 'different native task')
    return roster


def resolve(record):
    return {'low': low.SCENES, 'original': low.base.SCENES}[record['layer']][record['task']['scene_id']]


def assess(record, row):
    task, ref = record['task'], record['expected']
    need(set(row) == {'request','seed','bddl','predicates','state'} and
         row['request'] == task['request_id'] and type(row['seed']) is int and row['seed'] == ref['seed'] and
         row['bddl'] == ref['bddl'] and row['predicates'] == task['predicates'], 'changed trial')
    state = row['state']
    need(type(state) is dict and set(state) == {'mm','degrees','moving','off_surface','contact','true_predicates',
         'trace','end'} and all(type(state[k]) in (int,float) and math.isfinite(state[k]) and state[k] >= 0
         for k in ('mm','degrees')) and all(type(state[k]) is list for k in
         ('moving','off_surface','contact','true_predicates')), 'missing physics evidence')
    for k in ('trace','end'):
        need(type(state[k]) is str and len(state[k]) == 64 and set(state[k]) <= set('0123456789abcdef'), 'digest')
    stable = (state['mm'] <= 5 and state['degrees'] <= 5 and
              not any(state[k] for k in ('moving','off_surface','contact','true_predicates')))
    return dict(stable=stable, trace=state['trace'] == ref['trace'], end=state['end'] == ref['end'])


def recount(roster, rows):
    need(type(rows) is list and len(rows) == len(roster) == 12, 'incomplete panel')
    results = [assess(ref,r) for ref,r in zip(roster.values(), rows, strict=True)]
    exact = [all(r.values()) for r in results]
    starts = sum(a and b for a,b in zip(exact[::2],exact[1::2],strict=True))
    return dict(index=KIT, entry=ENTRY, ledger=digest(encode(rows)), requests=len(rows),
                trace=sum(r['trace'] for r in results), end=sum(r['end'] for r in results),
                stable=sum(r['stable'] for r in results), exact=sum(exact), exact_pairs=starts,
                cpu_gate=all(exact), camera_gate=None, policy_calls=0, score=None)


def write(path, doc):
    with path.open('xb') as f:
        f.write(encode(doc)+b'\n')


def measure(folder, roster, out):
    need(os.environ.get('CUDA_VISIBLE_DEVICES') == '' and 'MUJOCO_EGL_DEVICE_ID' not in os.environ,
         'CPU-only check')
    sys.path.insert(0, str(HERE.parent/'codex-031-atlas'))
    import native_reset as reset
    out.mkdir(mode=0o700, exist_ok=False)
    need(reset.configure(out) == STACK, 'different simulator stack')
    for i,record in enumerate(roster.values()):
        task = record['task']
        scene = resolve(record)
        path = folder/f'{i:04d}'/'episode.bddl'
        seed = task['seed']
        write(out/f'{i:04d}.lock', dict(kit=KIT, request=task['request_id']))
        env = reset.engine(path, seed)
        try:
            state = reset.observe(env, scene, seed)
            row = dict(request=task['request_id'], seed=seed, bddl=digest(path.read_bytes()),
                       predicates=env.env.parsed_problem['goal_state'], state=state)
            flags = assess(record,row)
            need(flags['stable'] == reset.passed(state), 'stability check changed')
            write(out/f'{i:04d}.json', row)
            print('checked', i, flags, flush=True)
        finally:
            env.close()
            del env
            gc.collect()
    rows = [load((out/f'{i:04d}.json').read_bytes()) for i in range(12)]
    card = recount(roster, rows)
    write(out/'rows.json', rows)
    write(out/'complete.json', card)
    return card


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kit', type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--measure', type=Path, help='new private CPU evidence directory')
    mode.add_argument('--read', type=Path, help='recount a complete rows.json')
    mode.add_argument('--validate-only', action='store_true')
    a = parser.parse_args()
    folder = a.kit.resolve(strict=True)
    records = lock(folder)
    if a.measure:
        value = measure(folder, records, a.measure)
    elif a.read:
        value = recount(records, load(a.read.read_bytes()))
    else:
        value = dict(kit=KIT, requests=len(records), cpu_gate=None, score=None)
    print(encode(value).decode())
