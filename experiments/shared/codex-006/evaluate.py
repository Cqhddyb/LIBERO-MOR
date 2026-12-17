"""Matched, fixed-window GPU evaluation. Ground truth stays in the evaluator."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import sys
from importlib.metadata import version

import numpy as np

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / 'codex-004'
sys.path.insert(0, str(BASE))
from audit import CAMERAS, LIB, healthy, inside, read_source, refs, state_hash, target_addresses
from check_layouts import ControlEnv
from oracle import Fingers
from verify import read, key
from scoring import score_trace
from libero.libero.benchmark.vla_adapters import make_vla_observation
import torch

HORIZON = 280
INPUTS = [c + '_image' for c in CAMERAS] + ['robot0_eef_pos', 'robot0_eef_quat', 'robot0_gripper_qpos']
WEIGHTS = {'intact': ('intact_zero/l16d_aug_100k.pt', 'b888dcb0e929a4d1860ca11c8f890b47e5258b0829b4d371aaeb8e53f75f7055'),
           'smol': ('smolvla_libero/model.safetensors', '9a9f6413e42c0f332fccbce9a0dc796af2790f82cf002f791cdbf7e01e1afca8')}


def load_policy(name):
    root = Path(os.environ['ROBODIAG_MODELS'])
    path, expected = WEIGHTS[name]
    weights = root / 'checkpoints' / path
    sha = hashlib.sha256()
    with weights.open('rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            sha.update(block)
    assert sha.hexdigest() == expected
    if name == 'intact':
        from libero.libero.benchmark.models.intact_zero_adapter import INTACTZeroAdapter
        code_dir = root / 'repos/INTACT-zero-6bed47a/junhanpro/Libero/MD'
        adapter = INTACTZeroAdapter(str(weights), code_dir=code_dir, device='cuda:0')
        assert next(adapter._policy.model.parameters()).is_cuda
    else:
        from vla_diag_layer3.adapters_extra import SmolVLALiberoPolicy
        adapter = SmolVLALiberoPolicy(weights.parent, device='cuda:0')
        assert next(adapter.model.parameters()).is_cuda and adapter.replan_horizon == 10
    return adapter


def restore(env, ref, row, source, vectors):
    names = row['A'], row['B']
    off, _ = target_addresses(env.sim.model._model, names)
    state = source.copy()
    xy = 1 + off[:, None] + np.arange(2)
    if ref['layout'] == 'swapped':
        state[xy] = source[xy[::-1]]
    assert state_hash(state) == ref['layout_hash'] and state_hash(source) == ref['source_hash']
    env.seed(int(row['init_index']))
    env.reset()
    env.set_wait_phase(True)
    env.set_init_state(state)
    np.testing.assert_array_equal(env.get_sim_state(), state)
    for t in range(11):
        if t:
            obs, _, done, _ = env.step(np.array([0.]*6 + [-1.], dtype=np.float32))
            assert not done
            if t == 10:
                env.set_wait_phase(False)
                obs = env.on_wait_complete(obs)
        env.sim.forward()
        healthy(env)
        assert not any(inside(env, n) for n in names)
    actual = env.get_sim_state()
    original = vectors[f"{row['source_task']}_{row['init_index']}_{ref['layout']}"]
    assert state_hash(original) == ref['handover_hash']
    diff = float(np.abs(original - actual).max())
    assert diff <= 1e-6, diff
    return obs, state_hash(actual), diff


def digest(array):
    return hashlib.sha256(np.ascontiguousarray(array).tobytes()).hexdigest()


def run_episode(model, policy, env, row, ref, states, seed, vectors, observer=None):
    from OpenGL import GL
    task, idx, cell = key(row)
    obs, h, diff = restore(env, ref, row, states[idx], vectors)
    renderer = GL.glGetString(GL.GL_RENDERER).decode()
    assert torch.cuda.get_device_name().split('RTX ')[-1] in renderer and list(env.sim._render_context_offscreen.vopt.geomgroup[:2]) == [0, 1]
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if model == 'oft':
        policy.reset(seed)
    else:
        policy.reset()
    expected_key = ''
    if model == 'intact':
        policy.set_episode_context(suite='libero_object', task_name=task)
        if policy._policy.model.tasked:
            expected_key = 'libero_object/' + task
    target = row['target']
    other = row['B'] if target == row['A'] else row['A']
    detector = Fingers(env)
    first, grasp_t, done_t, tail = 'none', None, None, 0
    frames, actions = [], []
    hashes = [digest(obs[k]) for k in INPUTS]
    if observer is not None:
        observer.start(env, row)
    for t in range(1, HORIZON + 1):
        inputs = {k: obs[k].copy() for k in INPUTS}
        for k in INPUTS[:2]:
            img = inputs[k]
            assert img.shape == (256, 256, 3) and img.dtype == np.uint8
            if t == 1:
                assert np.ptp(img) > 1
        if model == 'intact':
            inputs = {k: inputs[k] for k in INPUTS[:2]}
        observation = make_vla_observation(inputs, row['instruction'])
        action = np.asarray(policy.predict(observation), dtype=np.float32).copy()
        assert action.shape == (7,) and np.isfinite(action).all()
        meta = policy.last_diagnostics
        if model in ('smol', 'oft'):
            assert meta.get('tokenizer_truncated') is False and meta['prompt_token_len'] > 0
        else:
            assert meta['task_key'] == expected_key
        actions.append(action.copy())
        obs, _, done, _ = env.step(action)
        if done and done_t is None:
            done_t = t
        env.sim.forward()
        healthy(env)
        mask, stable = detector.observe()
        if stable and grasp_t is None:
            first = 'A' if stable == [row['A']] else 'B' if stable == [row['B']] else 'other'
            grasp_t = t
        now = inside(env, target), inside(env, other)
        frames.append(now)
        if observer is not None:
            observer.record(mask, stable, now)
        tail = tail + 1 if now[0] and not mask else 0
    summary = score_trace(frames, HORIZON)
    actions = np.stack(actions)
    block = int(meta['replan_horizon'])
    metrics = dict(model=model, source_task=task, init_index=idx, cell=cell, target=target,
                   seed=seed, task_key=expected_key, handover_hash=h, max_abs=diff,
                   match_004=h == row['handover_hash'], input_hashes=hashes,
                   block=block, prompt_tokens=meta.get('prompt_token_len'), first_action=actions[0].tolist(),
                   chunk_hash=digest(actions[:block]), actions_hash=digest(actions), first_grasp=first,
                   grasp_t=grasp_t, source_done=done_t, stable=tail >= 10, tail=tail, **summary)
    return metrics, actions


def main(name, task_id, idx, output, vectors):
    assert torch.cuda.is_available() and torch.cuda.get_device_name().endswith(('RTX 4090', 'RTX 5090'))
    gpu = os.environ['CUDA_VISIBLE_DEVICES']
    assert gpu.isdigit() and gpu == os.environ['MUJOCO_EGL_DEVICE_ID'] and torch.cuda.device_count() == 1
    table = {key(r): r for r in read(BASE / 'physical_v1.csv')}
    task = sorted({k[0] for k in table})[task_id]
    cells = [r for k, r in table.items() if k[:2] == (task, idx)]
    assert len(cells) == 4 and all(r['physics'] == 'witnessed' for r in cells)
    assert all(r['split'] in ('dev', 'diagnostic') for r in cells)
    seed = 60100 + 100 * task_id + idx
    policy = load_policy(name)
    print('Loaded', name, torch.cuda.get_device_name(), flush=True)
    states, _ = read_source(task, cells[0])
    reference = refs()
    env = ControlEnv(bddl_file_name=str(LIB / 'bddl_files/libero_object' / (task + '.bddl')),
                     use_camera_obs=True, has_renderer=False, has_offscreen_renderer=True,
                     hard_reset=False, control_freq=20, camera_names=list(CAMERAS),
                     camera_heights=256, camera_widths=256, benchmark_distractor_pool=0,
                     image_degradation='none')
    results, baseline = [], {}
    try:
        with np.load(vectors, allow_pickle=False) as trusted:
            for row in cells:
                layout = row['cell'].split('_')[0]
                ref = reference[task, idx, layout]
                r, actions = run_episode(name, policy, env, row, ref, states, seed, trusted)
                if layout in baseline:
                    partner, other = baseline[layout]
                    for field in ('seed', 'input_hashes', 'handover_hash', 'task_key', 'block'):
                        assert r[field] == partner[field], field
                    change = np.abs(actions - other)
                    r['delta'] = {k: float(change[:n].max()) for k, n in
                                  [('first', 1), ('chunk', r['block']), ('all', HORIZON)]}
                else:
                    baseline[layout] = r, actions
                print(row['cell'], r['first_grasp'], r['t_new'], r['t_old'], r['stable'], r.get('delta'), flush=True)
                results.append(r)
    finally:
        env.close()
        policy.close()
    packages = ['torch', 'numpy', 'scipy', 'robosuite', 'mujoco', 'numba', 'opencv-python']
    if name == 'smol':
        packages.extend(['lerobot', 'transformers'])
    output.mkdir(exist_ok=True, parents=True)
    payload = dict(gpu=torch.cuda.get_device_name(), device_index=int(gpu),
                   packages={p: version(p) for p in packages},
                   weight_sha256=WEIGHTS[name][1], peak_alloc_mib=round(torch.cuda.max_memory_allocated()/2**20, 1),
                   rows=results)
    dest = output / f'{name}-{task_id}-{idx}.json'
    with dest.open('x', encoding='utf-8', newline='\n') as f:
        json.dump(payload, f, indent=2, allow_nan=False)
        f.write('\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('model', choices=WEIGHTS)
    p.add_argument('task_id', type=int, choices=range(10))
    p.add_argument('index', type=int, choices=range(10))
    p.add_argument('out', type=Path)
    p.add_argument('vectors', type=Path)
    args = p.parse_args()
    main(args.model, args.task_id, args.index, args.out, args.vectors)
