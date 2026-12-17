"""Replay 011 prefixes, then query reset policies without executing their outputs."""
import argparse
from functools import partial
import json
import os
from pathlib import Path
import random
import sys

import numpy as np

from protocol12 import BRANCHES, FIELDS, STEPS, block_metrics, groups, intervene

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'codex-010'))
from handoff import OFT, ev, group, pixels


def magnitude(now, old):
    a, b = ([obs[k].astype(float) for k in FIELDS] for obs in (now, old))
    q = abs(a[3] @ b[3]) / (np.linalg.norm(a[3]) * np.linalg.norm(b[3]))
    return dict(external_mae=float(np.abs(a[0] - b[0]).mean()),
                wrist_mae=float(np.abs(a[1] - b[1]).mean()),
                position_mm=float(1000 * np.linalg.norm(a[2] - b[2])),
                rotation_deg=float(np.degrees(2 * np.arccos(min(q, 1.)))),
                gripper_mm=float(1000 * np.linalg.norm(a[4] - b[4])))


def predict(policy, name, seed, inputs, instruction):
    random.seed(seed)
    np.random.seed(seed)
    ev.torch.manual_seed(seed)
    if name == 'oft':
        policy.reset(seed)
    else:
        policy.reset()
    actions = []
    for _ in range(8):
        view = ev.make_vla_observation({k: v.copy() for k, v in inputs.items()}, instruction)
        actions.append(np.asarray(policy.predict(view), dtype=np.float32).copy())
        meta = policy.last_diagnostics
        assert meta['tokenizer_truncated'] is False and meta['prompt_token_len'] > 0
        assert meta['replan_horizon'] == (10 if name == 'smol' else 8)
    return np.stack(actions), meta['prompt_token_len']


def load_011(root, stem, cell, cut):
    doc = json.loads((root / (stem + '.json')).read_bytes())
    ref, = [r for r in doc['rows'] if r['cell'] == cell]
    with np.load(root / (stem + '.npz'), allow_pickle=False) as f:
        a = f[cell]
    assert ref['cut'] == cut and ev.digest(a[:cut]) == ref['checkpoints'][str(cut)]['prefix']
    if doc['name'] != 'oracle':
        assert ev.digest(a[cut:].astype(np.float32)) == ref['actions']
    return ref, a


def episode(env, row, initial, ref, vectors, seed, name, policy, branch, *, root, key):
    from OpenGL import GL
    cell = row['cell']
    gold, trajectory = load_011(root, f'oracle-{key}-drop', cell, 130)
    obs, original, diff = ev.restore(env, ref, row, initial, vectors)
    assert ev.torch.cuda.get_device_name().split('RTX ')[-1] in GL.glGetString(GL.GL_RENDERER).decode()
    assert list(env.sim._render_context_offscreen.vopt.geomgroup[:2]) == [0, 1]
    assert original == gold['initial'] and pixels(obs) == gold['inputs']
    assert seed == gold['seed'] and gold['target'] == row['target']
    rec = dict(cell=cell, target=row['target'], seed=seed, initial=original, max_abs=diff,
               inputs=pixels(obs), checkpoints={})
    history, archive = {}, []
    for t, command in enumerate(trajectory[:130], 1):
        obs, _, _, _ = env.step(command.copy())
        env.sim.forward()
        ev.healthy(env)
        if t+20 in STEPS:
            history[t] = {k: obs[k].copy() for k in FIELDS}
        if t not in STEPS:
            continue
        old = history[t-20]
        point = dict(state=ev.state_hash(env.get_sim_state()), inputs=pixels(obs),
                     prefix=ev.digest(trajectory[:t]))
        expected = gold['checkpoints'][str(t)]
        assert all(expected[k] == v for k, v in point.items()), (cell, t)
        point.update(old=pixels(old), lag=magnitude(obs, old), branches={})
        blocks = []
        for arm in BRANCHES:
            data = intervene(obs, old, arm)
            hashes = pixels(data)
            a, tokens = predict(policy, name, seed, data, row['instruction'])
            assert hashes == pixels(data) and point['inputs'] == pixels(obs) and point['old'] == pixels(old)
            assert ev.state_hash(env.get_sim_state()) == point['state']
            blocks.append(a)
            score = block_metrics(a, blocks[0])
            score['changed'] = {str(i): h for i, h in enumerate(hashes) if point['inputs'][i] != h}
            point['branches'][arm] = score
            assert point.setdefault('tokens', tokens) == tokens
            if arm == 'repeat' or not score['changed']:
                assert a.tobytes() == blocks[0].tobytes()
        if t in (36, 130):
            section = 'approach' if t == 36 else 'drop'
            prev, full = load_011(root, f'{name}-{key}-{section}', cell, t)
            assert prev['tokens'] == tokens and prev['checkpoints'][str(t)] == expected
            assert blocks[0].tobytes() == full[t:t+8].astype(np.float32).tobytes(), (cell, t, name)
            point['matched_suffix'] = prev['actions']
        rec['checkpoints'][str(t)] = point
        archive.append(np.stack(blocks))
    return rec, np.stack(archive)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('name', choices=['smol', 'oft'])
    p.add_argument('out', type=Path)
    p.add_argument('root011', type=Path)
    p.add_argument('reference', type=Path)
    p.add_argument('groups', nargs='+', help='task:index')
    args = p.parse_args()
    assert __debug__ and tuple(ev.INPUTS) == FIELDS and args.out.name == args.root011.name
    assert ev.torch.cuda.device_count() == 1 and ev.torch.cuda.get_device_name().endswith(('RTX 4090', 'RTX 5090'))
    assert os.environ['CUDA_VISIBLE_DEVICES'] == os.environ['MUJOCO_EGL_DEVICE_ID']
    args.out.mkdir(parents=True, exist_ok=True)
    policy = OFT() if args.name == 'oft' else ev.load_policy('smol')
    print('Loaded', args.name, flush=True)
    try:
        with np.load(args.reference, allow_pickle=False) as vectors:
            for spec in args.groups:
                i, idx = map(int, spec.split(':'))
                assert (i, idx) in groups(args.out.name)
                out = args.out / f'{args.name}-{i}-{idx}.json'
                if not out.exists():
                    callback = partial(episode, root=args.root011, key=f'{i}-{idx}')
                    group(args.name, policy, 'probe', i, idx, vectors, out, run_episode=callback)
    finally:
        policy.close()


if __name__ == '__main__':
    main()
