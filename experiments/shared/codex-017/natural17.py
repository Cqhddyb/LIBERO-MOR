"""Reconstruct 007 natural episodes from private commands without running a policy."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'codex-016'))
from replay16 import (Fingers, digest, excursions, handover, healthy, inside,
                      load_groups, make_env, read_source, refs, state_hash)


def replay(env, row, ref, source, old, actions):
    assert actions.shape == (280, 7) and actions.dtype == np.float32
    assert np.isfinite(actions).all() and np.abs(actions).max() <= 1.000001
    assert digest(actions) == old['actions_hash'] and digest(actions[:old['block']]) == old['chunk_hash']
    assert old['first_action'] == actions[0].tolist()
    ids = handover(env, ref, row, source)
    initial = state_hash(env.get_sim_state())
    assert initial == old['handover_hash']
    m, d = env.sim.model._model, env.sim.data._data
    hand = env.env.robots[0].eef_site_id
    basin = m.site('basket_1_contain_region').id
    basket = m.body('basket_1_main').id
    def pose():
        return d.xpos[basket].copy(), d.xmat[basket].reshape(9).copy()
    names = (row['A'], row['B'])
    z0 = [d.xpos[k, 2] for k in ids]
    events = [bits for count, bits in old['runs'] for _ in range(count)]
    detector = Fingers(env)
    done_at, masks, track = None, [], [pose()]
    for t, (action, expected) in enumerate(zip(actions, events, strict=True), 1):
        _, _, done, _ = env.step(action.copy())
        if done and done_at is None:
            done_at = t
        env.sim.forward()
        healthy(env)
        mask, held = detector.observe()
        code = (int(bool(set(held) - set(names))) << 14) | (int(bool(mask)) << 15)
        for k, name in enumerate(names):
            pos = d.xpos[ids[k]]
            lift = name in held and pos[2] - z0[k] >= .05
            goal = inside(env, name)
            bits = (np.linalg.norm(pos-d.site_xpos[hand]) <= .1, name in mask, name in held, lift,
                    lift and np.linalg.norm(pos[:2]-d.site_xpos[basin, :2]) <= .05, goal, goal and not mask)
            code |= sum(int(flag) << (7*k+b) for b, flag in enumerate(bits))
        assert code == expected, (row['cell'], t, code, expected)
        masks.append({name: int(v) for name, v in sorted(mask.items())})
        track.append(pose())
    assert done_at == old['source_done']
    return dict(cell=row['cell'], names=names, initial=initial, actions=digest(actions), done=done_at,
                masks={str(i): frame for i, frame in enumerate(masks, 1) if frame},
                steps=len(masks), whole=excursions(track), last10=excursions(track[-11:]))


def group(src, out, model, i, j):
    stem = f'{model}-{i}-{j}'
    dest = out / (stem+'.json')
    raw = (src / (stem+'.json')).read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    if dest.exists():
        assert json.loads(dest.read_bytes())['sha'] == sha
        return stem
    table, frozen = load_groups(), refs()
    task = sorted({k[0] for k in table})[i]
    rows = table[task, j]
    env = make_env(task)
    results = []
    try:
        with np.load(src / (stem+'.npz'), allow_pickle=False) as data:
            assert set(data.files) == set(rows) and len(data.files) == 4
            for cell, old in zip(data.files, json.loads(raw)['rows'], strict=True):
                row = rows[cell]
                assert (old['model'], old['source_task'], old['init_index']) == (model, task, j)
                assert src.name == ('dev' if i == 0 else 'diagnostic') and old['cell'] == cell and row['target'] == old['target']
                results.append(replay(env, row, frozen[task,j,cell.split('_')[0]],
                                      read_source(task,row)[0][j], old, data[cell]))
    finally:
        env.close()
    tmp = dest.with_suffix('.tmp')
    tmp.write_text(json.dumps(dict(stem=stem, sha=sha, rows=results), separators=(',', ':'), allow_nan=False)+'\n')
    tmp.replace(dest)
    return stem


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('archive', type=Path)
    p.add_argument('out', type=Path)
    p.add_argument('stage', choices=['dev', 'diagnostic'])
    p.add_argument('--workers', type=int, default=12)
    a = p.parse_args()
    assert __debug__
    dest = a.out / a.stage
    parts = dest / 'natural'
    parts.mkdir(parents=True, exist_ok=True)
    pairs = [(0,0)] if a.stage == 'dev' else [(i,j) for i in range(3,7) for j in range(10)]
    with ProcessPoolExecutor(a.workers) as pool:
        jobs = [pool.submit(group, a.archive/a.stage, parts, model, i, j)
                for i, j in pairs for model in ('intact', 'smol', 'oft')]
        for job in as_completed(jobs):
            print('ok', job.result(), flush=True)
    files = sorted(parts.glob('*.json'))
    assert len(files) == len(jobs)
    tmp = dest / 'natural.tmp'
    tmp.write_bytes(b''.join(file.read_bytes() for file in files))
    tmp.replace(dest / 'natural.jsonl')
    print('complete', len(files)*4)
