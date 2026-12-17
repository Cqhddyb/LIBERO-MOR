"""Check the 015 and 016 anchors and roll out two mixed feedback paths."""
import argparse
from functools import partial
import json
import os
from pathlib import Path
import random
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / d) for d in ('codex-012', 'codex-015')]
from probe import OFT, ev, group, pixels, load_011
from protocol12 import FIELDS, groups
from events15 import STEPS, encode


def episode(env, row, initial, ref, vectors, seed, name, policy, branch, *, root, key, stage):
    from OpenGL import GL
    cell = row['cell']
    h = 10 if name == 'smol' else 8
    gold, archived = load_011(root / 'phase11' / stage, f'oracle-{key}-drop', cell, 130)
    point = gold['checkpoints']['110']
    assert seed == gold['seed']
    old = root / 'phase15' / stage / f'{name}-{key}.json'
    earlier = json.loads(old.read_bytes())
    with np.load(old.with_suffix('.npz'), allow_pickle=False) as f:
        control = f[cell]
    oldrow, = [r for r in earlier['rows'] if r['cell'] == cell]
    assert earlier['task'] == row['source_task'] and earlier['name'] == name
    assert oldrow['seed'] == seed and oldrow['target'] == row['target'] and oldrow['h'] == h
    phase16 = root / 'phase16' / stage / old.name
    other, = [r for r in json.loads(phase16.read_bytes())['rows'] if r['cell'] == cell]
    oldrow['paths']['E'] = other['paths']['E']
    with np.load(phase16.with_suffix('.npz'), allow_pickle=False) as f:
        control = np.concatenate([control, f[cell][1:2]])
    out = dict(cell=cell, target=row['target'], seed=seed, state=point['state'], h=h, paths={})
    arrays = []
    normal = None
    for arm in 'ABCEFG':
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
        rec = {}
        actions, sent, states = [], [], []
        events = []
        length = h + 8 if arm in 'ABCE' else STEPS
        for j in range(length):
            data = {k: obs[k].copy() for k in FIELDS}
            if j == h:
                rec['observed'] = pixels(data)
                if arm == 'A':
                    normal = {k: v.copy() for k, v in data.items()}
                if arm in 'CEFG':
                    replace = {'C': FIELDS, 'E': FIELDS[:2], 'F': FIELDS[1:2], 'G': FIELDS[:1]}[arm]
                    for k in replace:
                        data[k] = normal[k].copy()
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
            events.append(encode(mask.get(target, 0), bool(mask), ev.inside(env,target),
                                 np.linalg.norm(d.site_xpos[hand] - d.xpos[body]) <= .1,
                                 d.xpos[body,2] - initial_z >= .05))
        a = np.stack(actions)
        cmd = np.stack(sent)
        states = np.stack(states)
        rec.update(queue=ev.digest(a[:h]), prefix=ev.digest(states[:h]),
                   sent8=ev.digest(cmd[:8]), next8=ev.digest(a[h:h+8]))
        if arm in 'ABCE':
            old_path = oldrow['paths'][arm]
            assert all(v == old_path[k] for k,v in rec.items())
            assert bytes(events).hex() == old_path['events'][:2*length]
            assert a.tobytes() == control['ABCE'.index(arm), :length].tobytes()
        else:
            b = oldrow['paths']['B']
            assert all(rec[k] == b[k] for k in ('queue','prefix','sent8','observed'))
            assert bytes(events[:h]).hex() == b['events'][:2*h]
            rec.update(events=bytes(events).hex(), trace=ev.digest(states),
                       policy235=ev.digest(a), sent235=ev.digest(cmd))
            arrays.append(a)
        out['paths'][arm] = rec
    a,b,c,e,f,g = out['paths'].values()
    assert f['shown'] == b['shown'][:1] + a['shown'][1:2] + b['shown'][2:]
    assert g['shown'] == a['shown'][:1] + b['shown'][1:]
    assert e['shown'] == a['shown'][:2] + b['shown'][2:]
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
                    group(args.name, policy, 'mix', i, idx, vectors, out, run_episode=callback)
    finally:
        policy.close()
