"""Fixed-horizon rollout. The policy sees only the two cameras, ordinary robot state and text."""
from __future__ import annotations

import argparse
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import time

import numpy as np

from fixed_plan import (CHECKPOINT, EXPERIMENT, HERE, OPENPI, ROOT, SEED_NAMESPACE,
                        SUITES, digest, load, require, text_hash)

LIBERO = ROOT / 'libero/libero'
STATE = ('robot0_eef_pos', 'robot0_eef_quat', 'robot0_gripper_qpos', 'robot0_joint_pos', 'robot0_proprio')
CAMERAS = ('agentview_image', 'robot0_eye_in_hand_image')


def encode(data):
    return json.dumps(data, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def array_hash(value):
    a = np.ascontiguousarray(value)
    require(np.isfinite(a).all(), 'non-finite input')
    return sha256(encode([str(a.dtype), list(a.shape)]) + a.tobytes()).hexdigest()


def policy_view(obs):
    images = {k: obs[k] for k in CAMERAS}
    require(all(x.shape == (256, 256, 3) for x in images.values()), 'missing RGB')
    state = {k: obs[k] for k in STATE if k in obs}
    return images, state


def state_hash(env):
    from evaluate_vla import _terminal_state_receipt
    data = env.sim.data._data
    require(not np.any(data.warning.number), 'simulation warning')
    require(all(np.isfinite(getattr(data, key)).all() for key in ('qpos','qvel','ctrl','act')), 'simulation nonfinite')
    return _terminal_state_receipt(env)['sha256']


def settle(env, entry, row, policy=None):
    from evaluate_vla import _load_states, _seed_policy_runtime, _variant_contract_errors, paired_policy_seed
    seed = paired_policy_seed(entry, SEED_NAMESPACE)
    require(seed == row['policy_seed'], 'policy seed mismatch')
    states = _load_states(LIBERO / 'init_files' / entry['init_states_file'])
    _seed_policy_runtime(policy, seed)
    if policy is not None:
        import jax
        policy.reset()
        backend = policy.backend
        require(not backend._actions and not backend._is_pytorch_model and hasattr(backend.policy, '_rng'),
                'not the pinned JAX backend')
        # Python/NumPy/Torch seeds alone do not reset policy.infer() in this OpenPI revision.
        backend.policy._rng = jax.random.key(seed)
    env.reset(multimodal_episode_index=row['episode'])
    if row['condition'] != 'clean':
        errors = _variant_contract_errors(entry, env.get_task_variant())
        require(not errors, str(errors))
    env.set_wait_phase(True)
    try:
        env.set_init_state(states[row['init_state_id']])
        for _ in range(10):
            obs, _, done, _ = env.step(np.array([0, 0, 0, 0, 0, 0, -1], dtype=np.float32))
            require(not done, 'goal before first policy action')
    finally:
        env.set_wait_phase(False)
    return env.on_wait_complete(obs)


def run_steps(env, obs, horizon, predict):
    """LIBERO sets done to success. Requery the live policy, never pad or freeze."""
    frames = []
    language = str(env.language_instruction)
    initial = state_hash(env)
    initial_images, initial_state = policy_view(obs)
    image_hashes = {k: array_hash(v) for k, v in initial_images.items()}
    proprio_hashes = {k: array_hash(v) for k, v in initial_state.items()}
    sim_start = float(env.sim.data._data.time)
    start = time.perf_counter_ns()
    for t in range(horizon):
        images, proprio = policy_view(obs)
        require(str(env.language_instruction) == language, 'instruction changed mid-rollout')
        query, action, wait_ns = predict(images, language, proprio)
        require(action.shape == (7,) and np.isfinite(action).all() and np.abs(action).max() <= 1.00001,
                'invalid policy output')
        obs, _, hit, _ = env.step(action.copy())
        wall_ns = time.perf_counter_ns() - start
        sim_s = float(env.sim.data._data.time) - sim_start
        require(abs(sim_s - (t+1)/20) < 1e-6, 'physics clock drift')
        frame = dict(step=t, action=action.tolist(), query=query, wait_ns=wait_ns, wall_ns=wall_ns,
                     sim_s=round(sim_s, 9), observed_hit=bool(hit), state_sha256=state_hash(env))
        if t == 0:
            frame['images'] = image_hashes
            frame['proprio'] = proprio_hashes
        frames.append(frame)
    return dict(initial_state_sha256=initial, language=language, frames=frames)


def rollout(policy, row, entry):
    from libero.libero.envs import OffScreenRenderEnv
    from libero.libero.envs.multimodal_perturbations import PerturbationSchedule
    import jax
    require(row['status'] == 'planned' and row['task_id'] in (0, 1, 2), 'outside selection')
    active = row['condition'] != 'clean'
    kwargs = dict(bddl_file_name=str(LIBERO / 'bddl_files' / entry['bddl_file']),
                  camera_heights=256, camera_widths=256, render_gpu_device_id=0,
                  hard_reset=False, multimodal_seed=2026, benchmark_distractor_pool=0)
    if active:
        kwargs['multimodal_schedule'] = PerturbationSchedule([entry], seed=2026)
    env = OffScreenRenderEnv(**kwargs)
    try:
        obs = settle(env, entry, row, policy)
        def key_data():
            return np.asarray(jax.random.key_data(policy.backend.policy._rng)).tolist()
        rng_before = key_data()
        def predict(images, language, state):
            query = not policy.backend._actions
            start = time.perf_counter_ns()
            action = np.asarray(policy.predict(images, language, state), dtype=np.float32)
            return query, action, time.perf_counter_ns() - start
        result = run_steps(env, obs, row['horizon'], predict)
        meta = env.get_perturbation_metadata()
        if active:
            require(meta['application'][entry['implementation_level']] is True, 'intervention not delivered')
        require(rng_before != key_data(), 'no JAX inference')
        result.update(rng_before=rng_before, rng_after=key_data(), application=meta['application'],
                      original_instruction=entry['language_instruction'],
                      bddl_sha256=text_hash(LIBERO / 'bddl_files' / entry['bddl_file']),
                      init_sha256=sha256((LIBERO / 'init_files' / entry['init_states_file']).read_bytes()).hexdigest())
        return result
    finally:
        env.close()


def completed(run_dir, doc, suite):
    """Resume only finalized, whole, compatible episodes; never splice a trace."""
    expected = {r['id']:r for r in doc['rows'] if r['suite']==suite and r['status']=='planned'}
    runtimes = {}
    for f in run_dir.glob('runtime*.json'):
        runtime = json.loads(f.read_bytes())
        require(runtime['checkpoint_digest'] == CHECKPOINT and runtime['openpi_revision'] == OPENPI and
                runtime['suite'] == suite and runtime['plan_sha256'] == digest(doc), 'resume runtime drift')
        runtimes[digest(runtime)] = runtime
    found = set()
    for f in run_dir.glob('*.json.gz'):
        trial = json.loads(gzip.decompress(f.read_bytes()))
        key = f.name.removesuffix('.json.gz')
        require(key in expected and trial['row'] == expected[key] and trial['runtime_sha256'] in runtimes and
                trial['plan_sha256'] == digest(doc), 'unrecognized prior trial')
        require([t['step'] for t in trial['frames']] == list(range(expected[key]['horizon'])), 'partial trial')
        found.add(key)
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--suite', choices=SUITES, required=True)
    parser.add_argument('--openpi', type=Path, required=True)
    parser.add_argument('--checkpoint', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--resume', action='store_true')
    args = parser.parse_args()
    doc, entries = load()
    run_dir = args.output / args.suite
    import fcntl
    run_dir.mkdir(parents=True, exist_ok=args.resume)
    lock = (run_dir / '.rollout.lock').open('a')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    found = completed(run_dir, doc, args.suite)
    todo = [r for r in doc['rows'] if r['suite'] == args.suite and r['status'] == 'planned' and r['id'] not in found]
    print('finalized', len(found), 'pending', len(todo), flush=True)
    if not todo:
        return
    import record_provenance
    prov = record_provenance.build(checkpoint=args.checkpoint, openpi_repo=args.openpi, config_name='pi05_libero')
    require(prov['checkpoint_digest'] == CHECKPOINT and prov['openpi_revision'] == OPENPI, 'weights or revision drift')
    from libero.libero.benchmark.vla_policy import create_policy
    policy = create_policy('pi05', checkpoint_path=str(args.checkpoint), repo_path=str(args.openpi),
                           config_name='pi05_libero', device='cuda:0')
    try:
        backend = policy.load_checkpoint()
        import jax
        require(len(jax.devices()) == 1 and jax.devices()[0].platform == 'gpu', 'expected one GPU')
        require(backend.uses_proprio is False and backend.replan_steps == 5, 'NC or queue drift')
        # Compile once on synthetic camera values; reseed and clear queue before every real episode.
        warm = {k: np.zeros((256, 256, 3), dtype=np.uint8) for k in CAMERAS}
        before = time.perf_counter_ns()
        policy.predict(warm, 'warm up', {'robot0_proprio': np.zeros(8, dtype=np.float32)})
        receipt = dict(experiment=EXPERIMENT, plan_sha256=digest(doc), suite=args.suite,
                       checkpoint_digest=prov['checkpoint_digest'], openpi_revision=prov['openpi_revision'],
                       openpi_code={k:text_hash(args.openpi/'src/openpi'/k) for k in
                                    ('shared/download.py','policies/policy.py','policies/policy_config.py')},
                       backend=backend.last_diagnostics, device=jax.devices()[0].device_kind,
                       cuda_visible=os.environ.get('CUDA_VISIBLE_DEVICES'), warmup_ns=time.perf_counter_ns()-before,
                       runner_sha256=text_hash(Path(__file__)), jax=jax.__version__)
        with (run_dir / ('runtime-' + digest(receipt) + '.json')).open('xb') as f:
            f.write(encode(receipt) + b'\n')
        for row in todo:
            print('start', row['id'], flush=True)
            output = run_dir / (row['id'] + '.json.gz')
            trace = rollout(policy, row, entries[row['variant_id']])
            trace.update(row=row, plan_sha256=digest(doc), runtime_sha256=digest(receipt))
            partial = output.with_suffix('.' + digest(receipt) + '.partial')
            with partial.open('xb') as f:
                f.write(gzip.compress(encode(trace), compresslevel=6, mtime=0))
            os.link(partial, output)  # atomic, will not replace a completed episode
            partial.unlink()
            print(row['id'], len(trace['frames']), trace['frames'][-1]['sim_s'], flush=True)
    finally:
        policy.close()


if __name__ == '__main__':
    main()
