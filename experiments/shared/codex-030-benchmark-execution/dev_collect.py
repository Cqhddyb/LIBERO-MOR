"""Registered dev episodes only. Private tensors never belong in a source checkout."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

import numpy as np

from dev_corpus import ALL, HORIZON, PAIRS, directory, digest_file, reference, summarize, target_id
from dev_home import DEV, HERE, SHARED, pinned, require, source
from dev_home_wait import check_wait
import dev_views as views
from smolvla_external import image, state8


def policy_tensors(obs):
    """Round each sensor field at the worker boundary, before converting the quaternion."""
    pose = {k: np.asarray(obs[k], dtype=np.float32) for k in
            ('robot0_eef_pos', 'robot0_eef_quat', 'robot0_gripper_qpos')}
    arr = np.stack([image(obs, view + '_image') for view in views.VIEWS])
    state = state8(pose)
    require(arr.dtype == np.uint8 and arr.shape == (2, 3, 256, 256) and
            state.shape == (8,) and np.isfinite(state).all(), 'Sensor mismatch')
    return arr, state


def save(path, doc):
    with path.open('x', encoding='utf-8', newline='\n') as f:
        json.dump(doc, f, sort_keys=True, separators=(',', ':'), allow_nan=False)
        f.write('\n')


def trace(env, ids, key, expected, *, start=None, replay=None):
    """The CPU arm runs only the stored actions. Its event and state digest must be identical."""
    import audit
    import oracle
    import score21
    require((start is None) != (replay is None), 'mode')
    task, _, _, letter = key
    target = DEV[target_id(key)] + '_1'
    names = [DEV[x] + '_1' for x in (task, PAIRS[task])]
    other = names[int(letter == 'A')]
    body = ids[int(letter == 'B')]
    d = env.sim.data._data
    t0, z0 = float(d.time), float(d.xpos[body, 2])
    basket = env.sim.model._model.site('basket_1_contain_region').id
    hand = env.env.robots[0].eef_site_id
    goals, contacts, flags = [], [], []
    digest = sha256()
    first = 'none'
    if start is not None:
        data = dict(images=np.empty((HORIZON, 2, 3, 256, 256), dtype=np.uint8),
                    state=np.empty((HORIZON, 8), dtype='<f4'), action=np.empty((HORIZON, 7), dtype='<f8'))
        data['images'][0], data['state'][0] = policy_tensors(start)
    else:
        data = None

    def observe(t, obs, action, mask, stable, now, fingers):
        nonlocal first
        require(t == len(flags)+1 and abs(d.time - t0 - t/20) < 1e-7, 'clock')
        if data is not None:
            data['action'][t-1] = action
            if t < HORIZON:
                data['images'][t], data['state'][t] = policy_tensors(obs)
        if first == 'none' and stable:
            first = 'A' if stable == [names[0]] else 'B' if stable == [names[1]] else 'other'
        xyz = d.xpos[body]
        lift = target in stable and xyz[2] - z0 >= .050
        carry = lift and np.linalg.norm(xyz[:2] - d.site_xpos[basket, :2]) <= .050
        bits = (np.linalg.norm(xyz - d.site_xpos[hand]) <= .100, target in mask, target in stable,
                lift, carry, now[0], now[0] and not mask)
        flags.append(sum(int(bit) << j for j, bit in enumerate(bits)))
        contacts.append(dict(mask))
        goals.append(now)
        digest.update(np.asarray(env.get_sim_state(), dtype='<f8').tobytes())
        digest.update(json.dumps([t, mask, now, flags[-1]], sort_keys=True).encode())
        return False

    if data is not None:
        row = dict(A=names[0], B=names[1], target=target)
        r = oracle.rollout(env, row, ids, on_step=observe)
        require(r['status'] == 'pass' and r['settled_frames'] == expected[4], 'Teacher drift')
        require(np.isfinite(data['action']).all() and np.abs(data['action']).max() <= 1, 'Action bounds')
    else:
        require(replay.shape == (HORIZON, 7) and replay.dtype == np.float64 and
                np.isfinite(replay).all() and np.abs(replay).max() <= 1, 'Replay bounds')
        fingers = oracle.Fingers(env)
        for t, action in enumerate(replay, 1):
            env.step(action.copy())
            env.sim.forward()
            audit.healthy(env)
            mask, stable = fingers.observe()
            observe(t, None, action, mask, stable, (audit.inside(env, target), audit.inside(env, other)), fingers)
    require(len(flags) == oracle.HORIZON == HORIZON, 'Horizon')
    score = score21.score(flags, contacts, target)
    signature = [first, *[score[k+'_first'] for k in ('grasp', 'lift', 'carry')], score['strict'],
                 not any(b for _, b in goals[-10:]), score['other_run3'], score['followed'], score['strict20']]
    require(signature == expected[:4] + expected[5:] and first == letter and score['strict20'] is True
            and not score['other_run3'], '06c event mismatch')
    return data, digest.hexdigest(), audit.state_hash(env.get_sim_state())


def run(task, root, cpu):
    require(__debug__ and type(task) is int and task in range(3), 'Scope')
    ref = reference()
    doc = json.loads(pinned(HERE / 'dev_home_wait.json', views.WAIT))
    check_wait(doc)
    expected = {(r['task'],r['init']): r['layouts'] for r in doc['groups'] if 20 <= r['init'] < 40}
    keys = [k for k in ALL if k[0] == task]
    require(len(keys) == 60, 'Assignment')
    sys.path[:0] = [str(SHARED / f'codex-{d}') for d in ('004','003','002','021')]
    if cpu:
        require(os.environ.get('CUDA_VISIBLE_DEVICES') == '', 'CPU only')
        import audit
        name, _, states = source(task)
        env = audit.make_env(name)
    else:
        env, states = views.open_scene(task)
    try:
        records = []
        for key in keys:
            path = root / directory(key)
            _, i, layout, letter = key
            obs, ids, start = views.handover(env, states, task, i, layout)
            require(start == ref[key][0], 'Handover mismatch')
            exp = expected[task, i][layout]['cells'][letter]
            if cpu:
                info = json.loads((path/'record.json').read_bytes())
                require(info['key'] == list(key) and info['handover'] == start and not info['cpu'], 'Wrong record')
                for k in ('images','state','action'):
                    require(digest_file(path/(k+'.npy')) == info['files'][k], 'Artifact digest')
                replay = np.load(path/'action.npy', allow_pickle=False)
                _, physics, terminal = trace(env, ids, key, exp, replay=replay)
                require(physics == info['trace'] and terminal == info['terminal'], 'Replay mismatch')
                records.append(dict(info, cpu=True))
            else:
                from OpenGL import GL
                require('RTX 5090' in GL.glGetString(GL.GL_RENDERER).decode(), 'Renderer')
                require(views.digests(views.tensors(obs)) == ref[key][1:], 'Changed 06d inputs')
                data, physics, terminal = trace(env, ids, key, exp, start=obs)
                state = sha256(data['state'][0].tobytes()).hexdigest()
                require(views.digests(data['images'][0]) == ref[key][1:3], 'Orientation')
                path.mkdir(parents=True, exist_ok=False)
                files = {}
                for k, arr in data.items():
                    p = path/(k+'.npy')
                    with p.open('xb') as out:
                        np.save(out, arr, allow_pickle=False)
                    files[k] = digest_file(p)
                info = dict(key=key, target=target_id(key), handover=start, frames=HORIZON,
                            state8=state, raw_agrees=(state == ref[key][3]), cpu=False, files=files,
                            trace=physics, terminal=terminal)
                save(path/'record.json', info)
            print('replay' if cpu else 'demo', directory(key), flush=True)
        if cpu:
            save(root/f'checked{task}.json', records)
    finally:
        env.close()


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--task', type=int, choices=range(3))
    p.add_argument('--cpu', action='store_true')
    p.add_argument('--join', type=Path)
    args = p.parse_args()
    if args.join:
        require(args.task is None and not args.cpu, 'Mixed modes')
        rows = [r for t in range(3) for r in json.loads((args.root / f'checked{t}.json').read_bytes())]
        result = summarize(rows)
        save(args.join, dict(rows=rows, summary=result))
        print(json.dumps(result))
    else:
        run(args.task, args.root, args.cpu)
