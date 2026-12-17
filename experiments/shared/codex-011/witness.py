"""Headless recovery witness sensitivity for the three unresolved cases in 011."""
import argparse
import json
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'codex-010'))
from handoff import Observer, ev, oracle


def trial(env, row, source, ref, prior, mm, lateral=0):
    ids = oracle.handover(env, ref, row, source)
    assert ev.state_hash(env.get_sim_state()) == prior['initial']
    track = Observer()
    track.start(env, row)
    assert ids == track.ids
    target = row['target']
    alt = row['A'] if row['target'] == row['B'] else row['B']
    prefix, suffix, states = [], [], {}

    def checkpoint(t):
        point = prior['checkpoints'][str(t)]
        states[str(t)] = ev.state_hash(env.get_sim_state())
        assert states[str(t)] == point['state']
        assert ev.digest(np.stack(prefix)) == point['prefix']

    def watch(t, obs, action, mask, held, now, detector):
        prefix.append(action.copy())
        track.record(mask, held, now)
        if t == 110:
            checkpoint(t)
            for _ in range(20):
                cmd = np.array([0.]*6 + [-1.])
                prefix.append(cmd.copy())
                env.step(cmd)
                env.sim.forward()
                ev.healthy(env)
                mask, held = detector.observe()
                track.record(mask, held, (ev.inside(env, target), ev.inside(env, alt)))
            checkpoint(130)
            return True
        return False

    assert oracle.rollout(env, row, ids, on_step=watch) is None
    base = oracle.grasp_pose

    def adjusted(m, d, body):
        center, orient, width, yaw = base(m, d, body)
        if lateral:
            center += orient.as_matrix()[:, 1] * (lateral / 1000)
        center[2] += mm / 1000
        return center, orient, width, yaw

    def record(t, obs, action, mask, held, now, detector):
        suffix.append(action.copy())
        track.record(mask, held, now)

    with patch.object(oracle, 'grasp_pose', adjusted):
        result = oracle.rollout(env, row, ids, on_step=record)
    assert len(prefix) == 130 and len(suffix) == 235
    digest = ev.digest(np.stack(suffix))
    if mm == 0 and not lateral:
        assert prior['runs'] == track.runs and prior['actions'] == digest and result['status'] == prior['reference']
    return dict(mm=mm, states=states, actions=digest, status=result['status'], runs=track.runs)


def run(root, out):
    groups, refs = oracle.load_groups(), oracle.refs()
    cases = []
    for i, idx, cell in [(3, 0, 'original_B'), (4, 1, 'original_A'), (6, 2, 'original_A')]:
        g = json.loads((root / f'oracle-{i}-{idx}-drop.json').read_bytes())
        task = g['task']
        r, = [x for x in g['rows'] if x['cell'] == cell]
        assert r['reference'] != 'pass'
        row = groups[task, idx][cell]
        states, _ = oracle.read_source(task, row)
        env = oracle.make_env(task)
        try:
            rows = []
            for mm in (0, -6, -3, 3, 6):
                item = trial(env, row, states[idx], refs[task, idx, 'original'], r, mm)
                print(i, idx, cell, mm, item['status'], flush=True)
                rows.append(item)
            cases.append(dict(task=i, index=idx, cell=cell, trials=rows))
        finally:
            env.close()
    out.write_bytes((json.dumps(cases, separators=(',', ':'), allow_nan=False)+'\n').encode())


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('root', type=Path)
    p.add_argument('out', type=Path)
    args = p.parse_args()
    run(args.root, args.out)
