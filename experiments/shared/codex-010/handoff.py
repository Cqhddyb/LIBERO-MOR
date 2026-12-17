"""Evaluate a policy after an identical privileged prefix, without resetting physics."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'codex-007'))
from process import Observer, OFT, ev
import oracle


def pixels(obs):
    for name in ev.INPUTS[:2]:
        img = obs[name]
        assert img.shape == (256, 256, 3) and img.dtype == np.uint8 and np.ptp(img) > 1
    return [ev.digest(obs[k]) for k in ev.INPUTS]


def episode(env, row, initial, ref, vectors, seed, name, policy, cut):
    from OpenGL import GL
    obs, original, diff = ev.restore(env, ref, row, initial, vectors)
    assert ev.torch.cuda.get_device_name().split('RTX ')[-1] in GL.glGetString(GL.GL_RENDERER).decode()
    assert list(env.sim._render_context_offscreen.vopt.geomgroup[:2]) == [0, 1]
    out = dict(cell=row['cell'], target=row['target'], seed=seed, cut=cut, initial=original,
               max_abs=diff, inputs=pixels(obs), checkpoints={})
    prefix, actions = [], []
    track = Observer()
    track.start(env, row)
    j = int(row['target'] == row['B'])
    target, alt = track.names[j], track.names[1-j]
    contact = None

    def watch(t, observation, action, mask, held, now, detector):
        nonlocal obs, contact
        track.record(mask, held, now)
        prefix.append(action.copy())
        if t in (110, 165):
            xyz = track.d.xpos[track.ids[j]]
            dz = float(xyz[2] - track.z[j])
            xy = float(np.linalg.norm(xyz[:2] - track.d.site_xpos[track.basket, :2]))
            assert target in held and dz >= .05 and not any(now) and (t != 165 or xy <= .05), (out['cell'], t, held, dz, xy, now)
            out['checkpoints'][str(t)] = dict(state=ev.state_hash(env.get_sim_state()), inputs=pixels(observation),
                prefix=ev.digest(np.stack(prefix)), height=dz, xy=xy,
                events=hashlib.sha256(json.dumps(track.runs).encode()).hexdigest())
        if t == cut:
            obs, contact = observation, detector
            return True
        return False

    result = oracle.rollout(env, row, track.ids, on_step=watch)
    if cut == 0:
        assert result['status'] == 'pass' and len(prefix) == 235
        out.update(runs=track.runs, reference=result['status'])
        return out, np.stack(prefix)
    assert contact is not None and len(prefix) == cut and result is None
    random.seed(seed)
    np.random.seed(seed)
    ev.torch.manual_seed(seed)
    if name == 'oft':
        policy.reset(seed)
    else:
        policy.reset()
    tail, first_in = 0, None
    for t in range(1, 281-cut):
        data = {k: obs[k].copy() for k in ev.INPUTS}
        act = np.asarray(policy.predict(ev.make_vla_observation(data, row['instruction'])), dtype=np.float32).copy()
        assert act.shape == (7,) and np.isfinite(act).all() and np.abs(act).max() <= 1.000001
        meta = policy.last_diagnostics
        assert meta['tokenizer_truncated'] is False and meta['prompt_token_len'] > 0
        assert meta['replan_horizon'] == (10 if name == 'smol' else 8)
        actions.append(act.copy())
        obs, _, _, _ = env.step(act)
        env.sim.forward()
        ev.healthy(env)
        mask, held = contact.observe()
        now = ev.inside(env, target), ev.inside(env, alt)
        track.record(mask, held, now)
        if now[0] and first_in is None:
            first_in = t
        tail = tail + 1 if now[0] and not mask else 0
        if t == 115:
            out['stable115'] = tail >= 10
    a = np.stack(actions)
    out.update(runs=track.runs, block=meta['replan_horizon'], tokens=meta['prompt_token_len'],
               first_in=first_in, stable=tail >= 10, tail=tail, actions=ev.digest(a))
    return out, a


def group(name, policy, cut, task_id, idx, vectors, out, *, run_episode=episode):
    table = ev.read(ev.BASE / 'physical_v1.csv')
    task = sorted({r['source_task'] for r in table})[task_id]
    cells = [r for r in table if ev.key(r)[:2] == (task, idx)]
    assert len(cells) == 4 and all(r['split'] in ('dev','diagnostic') and r['physics'] == 'witnessed' for r in cells)
    states, _ = ev.read_source(task, cells[0])
    refs = ev.refs()
    env = ev.ControlEnv(bddl_file_name=str(ev.LIB / 'bddl_files/libero_object' / (task + '.bddl')),
                        use_camera_obs=True, has_renderer=False, has_offscreen_renderer=True,
                        hard_reset=False, control_freq=20, camera_names=list(ev.CAMERAS),
                        camera_heights=256, camera_widths=256, benchmark_distractor_pool=0,
                        image_degradation='none')
    rows, archived = [], {}
    try:
        for row in cells:
            ref = refs[task, idx, row['cell'].split('_')[0]]
            rec, a = run_episode(env, row, states[idx], ref, vectors, 60100+100*task_id+idx, name, policy, cut)
            rows.append(rec)
            archived[row['cell']] = a
            print(name, cut, task_id, idx, row['cell'], rec.get('stable', rec.get('reference')), flush=True)
    finally:
        env.close()
    info = policy.info if name == 'oft' else {'weight_sha256': ev.WEIGHTS[name][1]} if name == 'smol' else None
    record = dict(gpu=ev.torch.cuda.get_device_name(), device=int(os.environ['CUDA_VISIBLE_DEVICES']),
                  policy=info, name=name, task=task, index=idx, rows=rows)
    np.savez_compressed(out.with_suffix('.npz'), **archived)
    temp = out.with_suffix('.tmp')
    temp.write_bytes((json.dumps(record, separators=(',', ':'), allow_nan=False)+'\n').encode())
    temp.replace(out)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('name', choices=['oracle','smol','oft'])
    p.add_argument('out', type=Path)
    p.add_argument('reference', type=Path)
    p.add_argument('groups', nargs='+', help='task:index:cut')
    args = p.parse_args()
    assert ev.torch.cuda.device_count() == 1 and ev.torch.cuda.get_device_name().endswith(('RTX 4090','RTX 5090'))
    assert os.environ['CUDA_VISIBLE_DEVICES'] == os.environ['MUJOCO_EGL_DEVICE_ID']
    args.out.mkdir(parents=True, exist_ok=True)
    policy = OFT() if args.name == 'oft' else ev.load_policy('smol') if args.name == 'smol' else None
    print('Loaded', args.name, flush=True)
    try:
        with np.load(args.reference, allow_pickle=False) as vectors:
            for spec in args.groups:
                i, idx, cut = map(int, spec.split(':'))
                assert (i == 0 and idx == 0 or 3 <= i <= 6 and 0 <= idx < 10)
                assert cut in ((0,) if args.name == 'oracle' else (110,165))
                out = args.out / f'{args.name}-{i}-{idx}-{cut}.json'
                if not out.exists():
                    group(args.name, policy, cut, i, idx, vectors, out)
    finally:
        if policy is not None:
            policy.close()


if __name__ == '__main__':
    main()
