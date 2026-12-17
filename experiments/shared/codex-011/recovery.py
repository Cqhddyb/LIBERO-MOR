"""E1 and paired E4 interventions in continuous physics. Archive prefix and suffix separately."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'codex-010'))
from handoff import Observer, OFT, ev, group, oracle, pixels


def episode(env, row, initial, ref, vectors, seed, name, policy, branch):
    from OpenGL import GL
    obs, original, diff = ev.restore(env, ref, row, initial, vectors)
    assert ev.torch.cuda.get_device_name().split('RTX ')[-1] in GL.glGetString(GL.GL_RENDERER).decode()
    assert list(env.sim._render_context_offscreen.vopt.geomgroup[:2]) == [0, 1]
    cut = 36 if branch == 'approach' else 130
    out = dict(cell=row['cell'], target=row['target'], seed=seed, branch=branch, cut=cut,
               initial=original, max_abs=diff, inputs=pixels(obs), checkpoints={})
    prefix, actions = [], []
    track = Observer()
    track.start(env, row)
    j = int(row['target'] == row['B'])
    target, alt = track.names[j], track.names[1-j]
    body = track.ids[j]
    d = track.d
    start = d.xpos[body].copy()
    grasp = oracle.grasp_pose(env.sim.model._model, d, body)[0]
    contact = None

    def checkpoint(t, observation):
        xyz = d.xpos[body]
        out['checkpoints'][str(t)] = dict(
            state=ev.state_hash(env.get_sim_state()), inputs=pixels(observation),
            prefix=ev.digest(np.stack(prefix)), height=float(xyz[2] - start[2]),
            xy=float(np.linalg.norm(xyz[:2] - d.site_xpos[track.basket, :2])),
            events=hashlib.sha256(json.dumps(track.runs).encode()).hexdigest())

    def watch(t, observation, action, mask, held, now, detector):
        nonlocal obs, contact
        track.record(mask, held, now)
        prefix.append(action.copy())
        if t == 36:
            delta = d.site_xpos[track.hand] - grasp
            out['approach_xy'] = float(np.linalg.norm(delta[:2]))
            out['approach_z'] = float(delta[2])
            checkpoint(t, observation)
        if t == 110:
            assert target in held and d.xpos[body, 2] - start[2] >= .05 and not any(now)
            checkpoint(t, observation)
        if t == min(110, cut):
            obs, contact = observation, detector
            return True
        return False

    result = oracle.rollout(env, row, track.ids, on_step=watch)
    assert result is None and contact is not None

    def advance(action):
        observation, _, _, _ = env.step(action)
        env.sim.forward()
        ev.healthy(env)
        mask, held = contact.observe()
        track.record(mask, held, (ev.inside(env, target), ev.inside(env, alt)))
        return observation

    if cut == 130:
        command = np.array([0.]*6 + [1. if branch == 'hold' else -1.])
        for _ in range(20):
            prefix.append(command.copy())
            obs = advance(command.copy())
        checkpoint(130, obs)
        out['offset'] = float(np.linalg.norm(d.xpos[body, :2] - start[:2]))
    assert len(prefix) == cut
    if name == 'oracle':
        def record(t, ob, action, mask, held, now, detector):
            actions.append(action.copy())
            track.record(mask, held, now)
        witness = oracle.rollout(env, row, track.ids, on_step=record)
        out['reference'] = witness['status']
        assert len(actions) == 235
    else:
        random.seed(seed)
        np.random.seed(seed)
        ev.torch.manual_seed(seed)
        if name == 'oft':
            policy.reset(seed)
        else:
            policy.reset()
        for _ in range(244 if cut == 36 else 235):
            data = {k: obs[k].copy() for k in ev.INPUTS}
            act = np.asarray(policy.predict(ev.make_vla_observation(data, row['instruction'])), dtype=np.float32).copy()
            assert act.shape == (7,) and np.isfinite(act).all() and np.abs(act).max() <= 1.000001
            meta = policy.last_diagnostics
            assert meta['tokenizer_truncated'] is False and meta['prompt_token_len'] > 0
            assert meta['replan_horizon'] == (10 if name == 'smol' else 8)
            actions.append(act.copy())
            obs = advance(act)
        out.update(block=meta['replan_horizon'], tokens=meta['prompt_token_len'])
    out.update(runs=track.runs, actions=ev.digest(np.stack(actions)))
    # Float32 policy actions round-trip exactly through the float64 archive.
    return out, np.vstack((prefix, actions))


def main():
    p = argparse.ArgumentParser()
    p.add_argument('name', choices=['oracle', 'smol', 'oft'])
    p.add_argument('out', type=Path)
    p.add_argument('reference', type=Path)
    p.add_argument('groups', nargs='+', help='task:index')
    args = p.parse_args()
    assert ev.torch.cuda.device_count() == 1 and ev.torch.cuda.get_device_name().endswith(('RTX 4090', 'RTX 5090'))
    assert os.environ['CUDA_VISIBLE_DEVICES'] == os.environ['MUJOCO_EGL_DEVICE_ID']
    args.out.mkdir(parents=True, exist_ok=True)
    policy = OFT() if args.name == 'oft' else ev.load_policy('smol') if args.name == 'smol' else None
    print('Loaded', args.name, flush=True)
    try:
        with np.load(args.reference, allow_pickle=False) as vectors:
            for spec in args.groups:
                i, idx = map(int, spec.split(':'))
                assert (args.out.name == 'dev' and i == idx == 0 or
                        args.out.name == 'diagnostic' and 3 <= i <= 6 and 0 <= idx < 3)
                for branch in (['drop'] if policy is None else ['approach', 'hold', 'drop']):
                    out = args.out / f'{args.name}-{i}-{idx}-{branch}.json'
                    if not out.exists():
                        group(args.name, policy, branch, i, idx, vectors, out, run_episode=episode)
    finally:
        if policy is not None:
            policy.close()


if __name__ == '__main__':
    main()
