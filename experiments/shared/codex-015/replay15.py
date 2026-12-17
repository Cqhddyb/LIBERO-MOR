"""Replay a full quartet cell on CPU, comparing archived actions, every state and event."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

from events15 import STEPS
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / d) for d in ('codex-004', 'codex-012')]
from oracle import Fingers, handover, healthy, make_env, read_source, refs, state_hash, inside
from audit import load_groups
from protocol12 import groups


def digest(array):
    return hashlib.sha256(array.tobytes()).hexdigest()


def replay(env, ref, source, row, prefix, policy, early, record):
    h = record['h']
    target = row['target']
    assert policy.shape == (3,STEPS,7) and policy.dtype == np.float32
    assert np.isfinite(policy).all() and np.abs(policy).max() <= 1.000001
    assert policy[:,:h+40].tobytes() == early.tobytes()
    terminal = {}
    for arm, a in zip('ABC', policy, strict=True):
        terminal[arm] = []
        r = record['paths'][arm]
        cmd = a.copy()
        if arm in 'BC':
            cmd[:8,6] = -1.
        assert digest(a) == r['policy235'] and digest(cmd) == r['sent235']
        assert digest(cmd[:h+40]) == r['commands']
        ids = handover(env, ref, row, source)
        d = env.sim.data._data
        body = ids[int(target == row['B'])]
        site = env.env.robots[0].eef_site_id
        start_z = float(d.xpos[body,2])
        fingers = Fingers(env)
        states = hashlib.sha256()
        observed = bytearray()
        for block in (prefix,cmd):
            for action in block:
                env.step(action.copy())
                env.sim.forward()
                healthy(env)
                mask, held = fingers.observe()
                if block is prefix:
                    continue
                states.update(np.ascontiguousarray(env.get_sim_state()).tobytes())
                bits = int(mask.get(target,0))
                if mask:
                    bits |= 4
                if inside(env,target):
                    bits |= 8
                if np.linalg.norm(d.site_xpos[site] - d.xpos[body]) <= .1:
                    bits |= 16
                if d.xpos[body,2] - start_z >= .05:
                    bits |= 32
                observed.append(bits)
                if len(observed) > STEPS - 10:
                    terminal[arm].append({name: int(v) for name, v in sorted(mask.items())})
            if block is prefix:
                assert state_hash(env.get_sim_state()) == record['state'] and target in held
        assert observed.hex() == r['events'] and states.hexdigest() == r['trace'], (row['cell'],arm)
    return terminal


def main():
    p = argparse.ArgumentParser()
    p.add_argument('root', type=Path)
    p.add_argument('stage', choices=['dev','diagnostic'])
    p.add_argument('model', choices=['oft','smol'])
    p.add_argument('task', type=int)
    p.add_argument('index', type=int)
    p.add_argument('cell', choices=['original_A','original_B','swapped_A','swapped_B'])
    p.add_argument('--contacts', type=Path, help='optional separate directory for terminal masks')
    args = p.parse_args()
    i, j, cell = args.task, args.index, args.cell
    assert __debug__ and (i,j) in groups(args.stage)
    stem = f'{args.model}-{i}-{j}'
    root = args.root / 'phase15' / args.stage
    raw = (root / (stem+'.json')).read_bytes()
    doc = json.loads(raw)
    record, = [r for r in doc['rows'] if r['cell'] == cell]
    task = doc['task']
    table = load_groups()
    assert task == sorted({k[0] for k in table})[i]
    row = table[task,j][cell]
    assert row['target'] == record['target'] and doc['name'] == args.model and doc['index'] == j
    ref = refs()[task,j,cell.split('_')[0]]
    source = read_source(task,row)[0][j]
    def load(phase, key):
        path = args.root / f'phase{phase}' / args.stage / (key+'.npz')
        with np.load(path, allow_pickle=False) as data:
            return data[cell]
    env = make_env(task)
    try:
        masks = replay(env, ref, source, row, load(11,f'oracle-{i}-{j}-drop')[:110], load(15,stem), load(14,stem), record)
    finally:
        env.close()
    sha = hashlib.sha256(raw).hexdigest()
    if args.contacts is not None:
        args.contacts.mkdir(parents=True, exist_ok=True)
        out = args.contacts / f'{stem}-{cell}.json'
        result = dict(stem=stem, cell=cell, sha=sha, target=record['target'], masks=masks)
        tmp = out.with_suffix('.tmp')
        tmp.write_bytes((json.dumps(result, separators=(',', ':')) + '\n').encode())
        tmp.replace(out)
    print(stem, cell, sha, flush=True)


if __name__ == '__main__':
    main()
