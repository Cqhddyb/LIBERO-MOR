"""Extend the paired 014 trajectories without stopping or resetting at the old endpoint."""
import argparse
from functools import partial
import json
import os
from pathlib import Path
import random
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'codex-012'))
from probe import OFT, ev, group, pixels, load_011
from protocol12 import FIELDS, groups
from events15 import STEPS, encode


def episode(env, row, initial, ref, vectors, seed, name, policy, branch, *, root, key, stage):
    from OpenGL import GL
    cell = row['cell']
    h = 10 if name == 'smol' else 8
    gold, archived = load_011(root / 'phase11' / stage, f'oracle-{key}-drop', cell, 130)
    path = root / 'phase13' / stage / f'{name}-{key}-{cell}.json'
    prev = json.loads(path.read_bytes())['checkpoints']['110']
    point = gold['checkpoints']['110']
    assert seed == gold['seed'] and prev['state'] == point['state']
    earlier = json.loads((root / 'phase14' / stage / f'{name}-{key}.json').read_bytes())
    oldrow, = [r for r in earlier['rows'] if r['cell'] == cell]
    assert earlier['task'] == row['source_task'] and earlier['name'] == name
    assert oldrow['seed'] == seed and oldrow['target'] == row['target'] and oldrow['h'] == h
    out = dict(cell=cell, target=row['target'], seed=seed, state=point['state'], h=h, paths={})
    arrays = []
    normal = None
    for arm in 'ABC':
        obs, start, _ = ev.restore(env, ref, row, initial, vectors)
        assert start == gold['initial'] and pixels(obs) == gold['inputs']
        assert ev.torch.cuda.get_device_name().split('RTX ')[-1] in GL.glGetString(GL.GL_RENDERER).decode()
        assert list(env.sim._render_context_offscreen.vopt.geomgroup[:2]) == [0, 1]
        target = row['target']
        body = env.sim.model._model.body(target+'_main').id
        hand = env.env.robots[0].eef_site_id
        d = env.sim.data._data
        initial_z = float(d.xpos[body, 2])
        fingers = ev.Fingers(env)
        for cmd in archived[:110]:
            obs, _, _, _ = env.step(cmd.copy())
            env.sim.forward()
            ev.healthy(env)
            _, held = fingers.observe()
        assert target in held and pixels(obs) == point['inputs'] and ev.state_hash(env.get_sim_state()) == point['state']
        assert d.xpos[body, 2] - initial_z >= .05
        random.seed(seed)
        np.random.seed(seed)
        ev.torch.manual_seed(seed)
        if name == 'oft':
            policy.reset(seed)
        else:
            policy.reset()
        rec = dict(endpoints={})
        actions, sent, states, masks = [], [], [], []
        events = []
        for j in range(STEPS):
            data = {k: obs[k].copy() for k in FIELDS}
            if j == h:
                rec['observed'] = pixels(data)
                if arm == 'A':
                    normal = {k: v.copy() for k, v in data.items()}
                if arm == 'C':
                    data = {k: v.copy() for k, v in normal.items()}
                rec['shown'] = pixels(data)
            act = np.asarray(policy.predict(ev.make_vla_observation(data, row['instruction'])), dtype=np.float32).copy()
            assert act.shape == (7,) and np.isfinite(act).all() and np.abs(act).max() <= 1.000001
            meta = policy.last_diagnostics
            assert meta['tokenizer_truncated'] is False and meta['prompt_token_len'] > 0 and meta['replan_horizon'] == h
            actions.append(act)
            command = act.copy()
            if arm != 'A' and j < 8:
                command[6] = -1.
            sent.append(command.copy())
            obs, _, _, _ = env.step(command)
            env.sim.forward()
            ev.healthy(env)
            states.append(env.get_sim_state().copy())
            mask, held = fingers.observe()
            masks.append(str(mask.get(target, 0)))
            events.append(encode(mask.get(target, 0), bool(mask), ev.inside(env,target),
                                 np.linalg.norm(d.site_xpos[hand] - d.xpos[body]) <= .1,
                                 d.xpos[body,2] - initial_z >= .05))
            if j+1-h in (8,40):
                rec['endpoints'][str(j+1-h)] = dict(hand=d.site_xpos[hand].tolist(),
                                                     target=d.xpos[body].tolist(), held=target in held)
        a = np.stack(actions)
        cmd = np.stack(sent)
        states = np.stack(states)
        rec.update(first=ev.digest(a[:8]), sent8=ev.digest(cmd[:8]), trace8=ev.digest(states[:8]),
                   queue=ev.digest(a[:h]), prefix=ev.digest(states[:h]), next8=ev.digest(a[h:h+8]),
                   policy=ev.digest(a[:h+40]), commands=ev.digest(cmd[:h+40]), contacts=''.join(masks[:h+40]))
        old = prev['arms']['clean' if arm == 'A' else 'open8']
        assert (rec['first'],rec['sent8'],rec['trace8']) == (old['policy'],old['sent'],old['trace'])
        assert rec['contacts'][:8] == old['contacts']
        assert rec == oldrow['paths'][arm], (name,key,cell,arm,'014 prefix')
        rec.update(events=bytes(events).hex(), trace=ev.digest(states),
                   policy235=ev.digest(a), sent235=ev.digest(cmd))
        out['paths'][arm] = rec
        arrays.append(a)
    a,b,c = out['paths'].values()
    assert a['queue'] == b['queue'] == c['queue']
    assert b['prefix'] == c['prefix'] and b['observed'] == c['observed']
    assert a['shown'] == c['shown'] and a['next8'] == c['next8']
    return out, np.stack(arrays)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('name', choices=['smol','oft'])
    p.add_argument('out', type=Path)
    p.add_argument('reference', type=Path)
    p.add_argument('prior', type=Path)
    p.add_argument('groups', nargs='+')
    args = p.parse_args()
    assert __debug__ and tuple(ev.INPUTS) == FIELDS
    assert ev.torch.cuda.device_count() == 1 and ev.torch.cuda.get_device_name().endswith(('RTX 4090','RTX 5090'))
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
                    callback = partial(episode, root=args.prior, key=f'{i}-{idx}', stage=args.out.name)
                    group(args.name, policy, 'long', i, idx, vectors, out, run_episode=callback)
    finally:
        policy.close()
