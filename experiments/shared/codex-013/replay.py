"""Replay archived 012 blocks under matched 011 dynamics. No camera, policy or GPU."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np


HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / d) for d in ('codex-004', 'codex-012')]
from oracle import Fingers, handover, healthy, make_env, read_source, refs, state_hash
from audit import load_groups
from protocol12 import BRANCHES, STEPS, groups


def digest(a):
    return hashlib.sha256(a.tobytes()).hexdigest()


def run_window(env, ref, row, source, prefix, start, point, commands):
    target = row['target']
    ids = handover(env, ref, row, source)
    assert state_hash(env.get_sim_state()) == start
    robot, d = env.env.robots[0], env.sim.data._data
    body = ids[int(target == row['B'])]
    site = robot.eef_site_id
    base_z = float(d.xpos[body, 2])
    fingers = Fingers(env)

    def advance(action):
        env.step(action.copy())
        env.sim.forward()
        healthy(env)
        return fingers.observe()

    for cmd in prefix:
        _, held = advance(cmd)
    z = float(d.xpos[body, 2])
    if len(prefix) == 110:
        assert target in held and z - base_z >= .05
    assert state_hash(env.get_sim_state()) == point['state']
    states, masks = [], []
    for cmd in commands:
        mask, _ = advance(cmd)
        masks.append(str(mask.get(target, 0)))
        states.append(env.get_sim_state().copy())
    return dict(trace=digest(np.stack(states)), contacts=''.join(masks),
                descent_mm=1000 * (z - float(d.xpos[body, 2])),
                xyz=d.site_xpos[site].tolist(), mat=d.site_xmat[site].tolist(),
                grip=d.qpos[robot._ref_gripper_joint_pos_indexes].tolist(),
                target=d.xpos[body].tolist())


def trial(env, ref, row, source, prefix, record, point, blocks, t):
    assert digest(prefix) == point['prefix'] and blocks.shape == (8, 8, 7)
    assert blocks.dtype == np.float32 and np.isfinite(blocks).all() and np.abs(blocks).max() <= 1.000001
    scores = {}
    arms = BRANCHES + (('open1', 'open2', 'open4', 'open8') if t == 110 else ())
    for arm in arms:
        branch = arm if arm in BRANCHES else 'clean'
        act = blocks[BRANCHES.index(branch)]
        assert digest(act) == point['branches'][branch]['sha']
        sent = act.copy()
        duration = int(arm[4:]) if arm.startswith('open') else 0
        sent[:duration, 6] = -1.
        outcome = run_window(env, ref, row, source, prefix, record['initial'], point, sent)
        if arm == 'clean':
            baseline = outcome
        if arm == 'repeat' or sent.tobytes() == blocks[0].tobytes():
            assert outcome == baseline
        scores[arm] = dict(policy=digest(act), sent=digest(sent),
                           overwritten=int(np.any(act != sent, axis=1).sum()),
                           steps_vs_clean=int(np.any(sent != blocks[0], axis=1).sum()),
                           switches=int(((sent[:, 6] > 0) != (blocks[0, :, 6] > 0)).sum()), **outcome)
    return dict(state=point['state'], prefix=point['prefix'], arms=scores)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('root', type=Path, help='parent of phase11, phase12 and phase13')
    p.add_argument('stage', choices=['dev', 'diagnostic'])
    p.add_argument('name', choices=['smol', 'oft'])
    p.add_argument('task', type=int)
    p.add_argument('index', type=int)
    p.add_argument('cell', choices=['original_A','original_B','swapped_A','swapped_B'])
    args = p.parse_args()
    i, j, cell = args.task, args.index, args.cell
    assert __debug__ and (i, j) in groups(args.stage)
    stage = args.stage
    stem = f'{args.name}-{i}-{j}'
    root = args.root / 'phase12' / stage
    path = args.root / 'phase13' / stage / f'{stem}-{cell}.json'
    if path.exists():
        return
    doc = json.loads((root / (stem+'.json')).read_bytes())
    assert doc['name'] == args.name and doc['index'] == j
    record, = [r for r in doc['rows'] if r['cell'] == cell]
    with np.load(root / (stem+'.npz'), allow_pickle=False) as f:
        blocks = f[cell]
    with np.load(args.root / 'phase11' / stage / f'oracle-{i}-{j}-drop.npz', allow_pickle=False) as f:
        cmds = f[cell]
    task = doc['task']
    rows = load_groups()
    assert task == sorted({k[0] for k in rows})[i]
    row = rows[task, j][cell]
    assert record['target'] == row['target']
    ref = refs()[task, j, cell.split('_')[0]]
    source = read_source(task, row)[0][j]
    result = dict(model=args.name, task=task, index=j, cell=cell, target=row['target'], checkpoints={})
    env = make_env(task)
    try:
        for n, t in enumerate(STEPS):
            point = record['checkpoints'][str(t)]
            result['checkpoints'][str(t)] = trial(env, ref, row, source, cmds[:t], record, point, blocks[n], t)
    finally:
        env.close()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(result, separators=(',', ':'), allow_nan=False)+'\n')
    temp.replace(path)
    print('done', path.stem, flush=True)


if __name__ == '__main__':
    main()
