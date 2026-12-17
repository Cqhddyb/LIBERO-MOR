"""Replay a full quartet cell on CPU, comparing archived actions, every state and event."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / d) for d in ('codex-004', 'codex-012', 'codex-015')]
from oracle import Fingers, handover, healthy, make_env, read_source, refs, state_hash, inside
from audit import load_groups
from protocol12 import groups
from events15 import STEPS


def digest(array):
    return hashlib.sha256(array.tobytes()).hexdigest()


def excursions(track):
    xyz, matrices = map(np.stack, zip(*track))
    distance = np.linalg.norm(xyz[1:] - xyz[0], axis=1)
    # tr(R(t) @ R(0).T) = 1 + 2 cos(theta)
    cos = (matrices[1:] @ matrices[0] - 1) / 2
    degrees = np.rad2deg(np.arccos(np.clip(cos, -1., 1.)))
    return [float(1000 * distance.max()), float(degrees.max())]


def replay(env, ref, source, row, prefix, policy, record, old):
    h = record['h']
    target = row['target']
    assert policy.shape == (5,STEPS,7) and policy.dtype == np.float32
    assert np.isfinite(policy).all() and np.abs(policy).max() <= 1.000001
    assert policy[1,:h].tobytes() == policy[3,:h].tobytes() == policy[4,:h].tobytes()
    terminal = {}
    for arm, a in zip('ABCDE', policy, strict=True):
        r = (old if arm in 'ABC' else record)['paths'][arm]
        anchor = record['paths'][arm]
        cmd = a.copy()
        if arm != 'A':
            cmd[:8,6] = -1.
        assert digest(a) == r['policy235'] and digest(cmd) == r['sent235']
        assert digest(a[:h]) == anchor['queue'] and digest(cmd[:8]) == anchor['sent8']
        assert digest(a[h:h+8]) == anchor['next8']
        ids = handover(env, ref, row, source)
        d = env.sim.data._data
        body = ids[int(target == row['B'])]
        site = env.env.robots[0].eef_site_id
        start_z = float(d.xpos[body,2])
        fingers = Fingers(env)
        states = hashlib.sha256()
        observed, contacts, masks, track = bytearray(), [], [], []
        basket = env.sim.model._model.body('basket_1_main').id
        def pose():
            return d.xpos[basket].copy(), d.xmat[basket].reshape(9).copy()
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
                if len(observed) == h:
                    assert states.hexdigest() == anchor['prefix']
                track.append(pose())
                code = int(target in mask) + 2*('basket_1' in mask) + 4*bool(set(mask)-{target,'basket_1'})
                contacts.append(str(code))
                if len(observed) > STEPS - 10:
                    masks.append({name: int(v) for name, v in sorted(mask.items())})
            if block is prefix:
                track.append(pose())
                assert state_hash(env.get_sim_state()) == record['state'] and target in held
        assert observed.hex() == r['events'] and states.hexdigest() == r['trace'], (row['cell'],arm)
        assert len(track) == STEPS + 1
        terminal[arm] = dict(contacts=''.join(contacts), masks=masks,
                             whole=excursions(track), last10=excursions(track[-11:]))
    return terminal


def main():
    p = argparse.ArgumentParser()
    p.add_argument('root', type=Path)
    p.add_argument('stage', choices=['dev','diagnostic'])
    p.add_argument('model', choices=['oft','smol'])
    p.add_argument('task', type=int)
    p.add_argument('index', type=int)
    p.add_argument('cell', choices=['original_A','original_B','swapped_A','swapped_B'])
    args = p.parse_args()
    i, j, cell = args.task, args.index, args.cell
    assert __debug__ and (i,j) in groups(args.stage)
    stem = f'{args.model}-{i}-{j}'
    root = args.root / 'phase16' / args.stage
    raw = (root / (stem+'.json')).read_bytes()
    doc = json.loads(raw)
    record, = [r for r in doc['rows'] if r['cell'] == cell]
    prior = (args.root / 'phase15' / args.stage / (stem+'.json')).read_bytes()
    old, = [r for r in json.loads(prior)['rows'] if r['cell'] == cell]
    assert all(record[k] == old[k] for k in ('state', 'seed', 'target', 'h'))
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
        actions = np.concatenate([load(15, stem), load(16, stem)])
        audit = replay(env, ref, source, row, load(11, f'oracle-{i}-{j}-drop')[:110], actions, record, old)
    finally:
        env.close()
    folder = root / 'replayed'
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f'{stem}-{cell}.json'
    result = dict(stem=stem, cell=cell, sha=hashlib.sha256(raw).hexdigest(),
                  prior=hashlib.sha256(prior).hexdigest(), audit=audit)
    tmp = out.with_suffix('.tmp')
    tmp.write_bytes((json.dumps(result, separators=(',', ':'), allow_nan=False) + '\n').encode())
    tmp.replace(out)
    print(stem, cell, result['sha'], flush=True)


if __name__ == '__main__':
    main()
