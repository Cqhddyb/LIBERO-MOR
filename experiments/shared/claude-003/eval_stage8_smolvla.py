"""Evaluate Stage 8 SmolVLA arms on unseen diagnostic tasks (3-6) and 37 unsealed clean tasks.

Modes:
- --eval-mode diagnostic: runs formal Stage 5/6 battery (tasks 3-6, 160 E0 + 48 E1 + 48 E4-static
  = 256 trajectories per arm), archiving atomic .npz and .raw.json for independent CPU replay.
- --eval-mode clean_retention: evaluates 37 unsealed official LIBERO tasks x 5 seeds = 185 episodes
  across libero_spatial (10), libero_goal (10), libero_10 (10), and libero_object (7 unsealed tasks),
  strictly excluding the 3 sealed holdout tasks (orange_juice, salad_dressing, tomato_sauce).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import time

import numpy as np

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
ROOT = SHARED.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(SHARED / 'codex-010'))

CELLS = ('original_A', 'original_B', 'swapped_A', 'swapped_B')
DIAGNOSTIC_TASKS = (3, 4, 5, 6)
SEALED_TASKS = (7, 8, 9)
SEALED_SOURCE_TASKS = frozenset({
    'pick_up_the_orange_juice_and_place_it_in_the_basket',
    'pick_up_the_salad_dressing_and_place_it_in_the_basket',
    'pick_up_the_tomato_sauce_and_place_it_in_the_basket',
})
CORE_PROBES = {'E0': (0, 280), 'E1': (36, 244), 'E4-static': (130, 235)}
EXT_PROBES = {'E0': (0, 280)}
TASK_MAX_STEPS = {
    'libero_spatial': 220,
    'libero_object': 280,
    'libero_goal': 300,
    'libero_10': 520,
}
SUITES = ('libero_spatial', 'libero_object', 'libero_goal', 'libero_10')


def assert_diagnostic_scope(task_id: int, init_idx: int) -> None:
    if task_id in SEALED_TASKS:
        raise ValueError(f'Task {task_id} is in sealed reserved holdout (7-9)')
    if task_id not in DIAGNOSTIC_TASKS or not (0 <= init_idx <= 9):
        raise ValueError(f'Out-of-scope diagnostic pair: {task_id}:{init_idx}')


def assert_clean_task_unsealed(suite: str, task_name: str) -> None:
    if suite == 'libero_object' and task_name in SEALED_SOURCE_TASKS:
        raise ValueError(f'Refusing to evaluate sealed holdout task in clean retention: {task_name}')


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(8 << 20), b''):
            h.update(block)
    return h.hexdigest()


def _sim():
    from handoff import Observer, ev, oracle, pixels
    from libero.libero.benchmark.vla_adapters import make_vla_observation

    return Observer, ev, oracle, pixels, make_vla_observation


def verify_host_gates(work: Path, gpu: str) -> Path:
    _, ev, _, _, _ = _sim()
    expected = json.loads((SHARED / 'codex-020/sim_env_gate_5090.json').read_bytes())
    candidates = [
        work / f'gate-{gpu}.log',
        work.parent / f'phase_claude002/gate-{gpu}.log',
        work.parent / f'phase_claude001/gate-{gpu}.log',
    ]
    log = next((p for p in candidates if p.is_file()), None)
    assert log is not None, f'Missing 020 gate log for GPU {gpu}: {candidates}'
    g = json.loads(log.read_bytes().splitlines()[-1])
    assert g['gate_passed'] and expected['gate_passed'] and g['checks'] == expected['checks']
    assert g['versions'] == expected['versions'] and g['gpu_visible'] == gpu
    assert g['sim']['renderer'] == expected['renderer']
    assert g['python']['version'].split()[0] == expected['python']
    assert g['sim']['state_sha256'] == expected['state_sha256']
    c3 = json.loads((SHARED / 'codex-003/summary.json').read_bytes())
    for rel_xml, expected_digest in c3['xml_sha256'].items():
        assert sha256_file(ev.LIB / 'assets' / rel_xml) == expected_digest, rel_xml
    trusted = ev.BASE / 'phase4-reference.npz'
    assert sha256_file(trusted) == g['reference']['sha256'] == expected['reference_artifact']['sha256']
    return trusted


def load_smolvla(checkpoint_dir: Path, horizon: int):
    import torch
    from vla_diag_layer3.adapters_extra import SmolVLALiberoPolicy

    pol = SmolVLALiberoPolicy(checkpoint_dir, device='cuda:0', n_action_steps=horizon)
    assert next(pol.model.parameters()).is_cuda and pol.replan_horizon == horizon
    return pol


def load_diag_group(work: Path, task_id: int, init_idx: int, *, scope=None):
    _, ev, _, _, _ = _sim()
    assert_diagnostic_scope(task_id, init_idx)
    if scope is None:
        table = ev.read(ev.BASE / 'physical_v1.csv')
        tasks = sorted({r['source_task'] for r in table})
        task_name = tasks[task_id]
        rows = {r['cell']: r for r in table if ev.key(r)[:2] == (task_name, init_idx)}
        cells, all_refs = CELLS, ev.refs()
    else:
        task_name, rows, cells, all_refs = scope(ev.BASE, task_id, init_idx)
    assert task_name not in SEALED_SOURCE_TASKS
    seed = 60100 + 100 * task_id + init_idx
    assert cells and set(rows) == set(cells) <= set(CELLS)
    for cell, row in rows.items():
        assert row['split'] == 'diagnostic' and row['physics'] == 'witnessed'
        assert row['target'] == row[cell[-1]]

    source_states, _ = ev.read_source(task_name, rows['original_A'])
    source_vec = source_states[init_idx]
    old007_doc = json.loads((SHARED / f'codex-007/diagnostic/oft-{task_id}-{init_idx}.json').read_bytes())
    old007_rows = {r['cell']: r for r in old007_doc['rows']}

    is_core = init_idx <= 2
    old011_rows = {}
    prefixes = {}
    if is_core:
        gold = json.loads((SHARED / f'codex-011/diagnostic/oracle-{task_id}-{init_idx}-drop.json').read_bytes())
        assert gold['task'] == task_name and gold['index'] == init_idx
        old011_rows = {r['cell']: r for r in gold['rows']}
        npz_candidates = [
            work.parent / f'phase11/diagnostic/oracle-{task_id}-{init_idx}-drop.npz',
            ROOT / f'phase11/diagnostic/oracle-{task_id}-{init_idx}-drop.npz',
        ]
        npz_path = next((p for p in npz_candidates if p.is_file()), None)
        assert npz_path is not None, f'Missing oracle drop archive for {task_id}:{init_idx}'
        with np.load(npz_path, allow_pickle=False) as arc:
            for cell in cells:
                prefix = arc[cell][:130].copy()
                old = old011_rows[cell]
                for t in (36, 110, 130):
                    assert ev.digest(prefix[:t]) == old['checkpoints'][str(t)]['prefix']
                prefixes[cell] = prefix

    specs = {}
    for cell in cells:
        row = rows[cell]
        ref = all_refs[task_name, init_idx, cell.split('_')[0]]
        specs[cell] = (row, ref, source_vec, old007_rows[cell], old011_rows.get(cell), prefixes.get(cell))
    return task_name, seed, specs


def run_diag_arm(env, cell_spec, vectors, policy, seed: int, arm_probe: str, probes: dict, archive: dict, cell: str):
    import torch
    from OpenGL import GL

    Observer, ev, oracle, pixels, make_vla_observation = _sim()
    row, ref, source, o7, o11, prefix = cell_spec
    cut, length = probes[arm_probe]
    obs, initial, diff = ev.restore(env, ref, row, source, vectors)
    obs_hashes = pixels(obs)
    assert initial == o7['handover_hash'] and obs_hashes == o7['input_hashes']
    if o11 is not None:
        assert initial == o11['initial'] and obs_hashes == o11['inputs']

    renderer = GL.glGetString(GL.GL_RENDERER).decode()
    assert ev.torch.cuda.get_device_name() in renderer

    observer = Observer()
    observer.start(env, row)
    detector = ev.Fingers(env)
    j = int(row['target'] == row['B'])
    target, other = observer.names[j], observer.names[1 - j]
    body, d = observer.ids[j], observer.d
    grasp_xyz = oracle.grasp_pose(env.sim.model._model, d, body)[0]
    states = hashlib.sha256()
    contacts, checkpoints = [], {}
    done_t = None
    first_grasp, grasp_t = 'none', None

    def advance(action: np.ndarray, t: int, track: bool):
        nonlocal obs, done_t, first_grasp, grasp_t
        obs, _, done, _ = env.step(action.copy())
        env.sim.forward()
        ev.healthy(env)
        if done and done_t is None:
            done_t = t
        states.update(np.asarray(env.get_sim_state(), dtype='<f8').tobytes())
        mask, held = detector.observe()
        if track and held and grasp_t is None:
            first_grasp = 'A' if held == [row['A']] else 'B' if held == [row['B']] else 'other'
            grasp_t = t - cut
        inside_pair = ev.inside(env, target), ev.inside(env, other)
        observer.record(mask, held, inside_pair)
        contacts.append({k: int(v) for k, v in mask.items()})
        return mask, held, inside_pair

    if cut > 0:
        assert o11 is not None and prefix is not None
        z110 = None
        for t, a in enumerate(prefix[:cut], 1):
            mask, held, inside_pair = advance(a, t, track=False)
            if t >= 111:
                assert not any(inside_pair)
            if t not in (36, 110, 130):
                continue
            pt = o11['checkpoints'][str(t)]
            assert ev.state_hash(env.get_sim_state()) == pt['state'] and pixels(obs) == pt['inputs']
            assert hashlib.sha256(json.dumps(observer.runs).encode()).hexdigest() == pt['events']
            checkpoints[str(t)] = pt['state']
            if t == 36:
                delta = d.site_xpos[observer.hand] - grasp_xyz
                assert np.linalg.norm(delta[:2]) <= 0.030 and 0.100 <= delta[2] <= 0.170
            if t == 110:
                z110 = float(d.xpos[body, 2])
                assert target in held and z110 - observer.z[j] >= 0.050
            if t == 130:
                assert z110 is not None and z110 - d.xpos[body, 2] >= 0.050
                assert all(target not in m for m in contacts[-5:])

    handoff_inputs = pixels(obs)
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    policy.reset()

    actions = []
    for k in range(length):
        inputs = {key: obs[key].copy() for key in ev.INPUTS}
        vla_obs = make_vla_observation(inputs, row['instruction'])
        a = np.asarray(policy.predict(vla_obs), dtype=np.float32).copy()
        assert a.shape == (7,) and np.isfinite(a).all() and np.abs(a).max() <= 1.0
        actions.append(a)
        advance(a, cut + k + 1, track=True)

    sent = np.stack(actions)
    archive[f'{cell}__{arm_probe}'] = sent
    return dict(
        cut=cut,
        steps=length,
        horizon=policy.replan_horizon,
        initial=initial,
        max_abs=diff,
        inputs=handoff_inputs,
        checkpoints=checkpoints,
        oracle_reference=o11['reference'] if o11 is not None else None,
        first_action=sent[0].tolist(),
        first_chunk_sent=ev.digest(sent[:policy.replan_horizon]),
        actions=ev.digest(sent),
        states=states.hexdigest(),
        source_done=done_t,
        first_grasp=first_grasp,
        grasp_t=grasp_t,
        events=observer.runs,
        contacts=contacts,
    )


def run_diagnostic_mode(args, *, scope=None) -> int:
    if args.arm.startswith('prefix_') and scope is None:
        raise ValueError('Stage 8B requires the scoped evaluation entry point')
    Observer, ev, oracle, pixels, _ = _sim()
    gpu = os.environ['CUDA_VISIBLE_DEVICES']
    assert gpu.isdigit() and gpu == os.environ['MUJOCO_EGL_DEVICE_ID']

    work = Path(args.work_dir).resolve()
    raw_dir = work / args.arm / 'raw'
    raw_dir.mkdir(parents=True, exist_ok=True)
    trusted = verify_host_gates(work, gpu)

    specs_list = args.groups if args.groups else [f'{t}:{i}' for t in DIAGNOSTIC_TASKS for i in range(10)]
    pending = []
    for sp in specs_list:
        t_id, idx = map(int, sp.split(':'))
        assert_diagnostic_scope(t_id, idx)
        stem = f'{args.arm}-{t_id}-{idx}'
        if not (raw_dir / f'{stem}.raw.json').is_file():
            pending.append((t_id, idx, stem))
    if not pending:
        print(f'[{args.arm} gpu-{gpu}] all groups already done', flush=True)
        return 0

    ckpt_dir = Path(args.checkpoint).resolve()
    weights_sha = sha256_file(ckpt_dir / 'model.safetensors')
    policy = load_smolvla(ckpt_dir, args.horizon)
    gpu_name = ev.torch.cuda.get_device_name()

    with np.load(trusted, allow_pickle=False) as vectors:
        for t_id, idx, stem in pending:
            task_name, seed, cell_specs = load_diag_group(work, t_id, idx, scope=scope)
            probes = CORE_PROBES if idx <= 2 else EXT_PROBES
            scratch = Path(tempfile.mkdtemp(dir=raw_dir, prefix=f'incomplete-{stem}-'))
            archive = {}
            cells_out = {}
            env = ev.ControlEnv(
                bddl_file_name=str(ev.LIB / 'bddl_files/libero_object' / (task_name + '.bddl')),
                use_camera_obs=True,
                has_renderer=False,
                has_offscreen_renderer=True,
                hard_reset=False,
                control_freq=20,
                camera_names=list(ev.CAMERAS),
                camera_heights=256,
                camera_widths=256,
                benchmark_distractor_pool=0,
                image_degradation='none',
                render_gpu_device_id=int(gpu),
            )
            try:
                for cell in cell_specs:
                    row = cell_specs[cell][0]
                    arms_out = {}
                    for probe_name in probes:
                        arms_out[probe_name] = run_diag_arm(
                            env, cell_specs[cell], vectors, policy, seed, probe_name, probes, archive, cell
                        )
                    cells_out[cell] = dict(
                        cell=cell,
                        slot=row['target_slot'],
                        target=row['target'],
                        A=row['A'],
                        B=row['B'],
                        arms=arms_out,
                    )
                e0_ok = sum(1 for c in cell_specs if cells_out[c]['arms']['E0']['first_grasp'] == c[-1])
                print(f'[{args.arm} gpu-{gpu}] {stem} probes={list(probes)} e0_first_grasp_correct={e0_ok}/{len(cell_specs)}', flush=True)
            finally:
                env.close()

            doc = dict(
                schema='claude-003-stage8-raw-v1' if scope is None else 'stage8b-scoped-raw-v1',
                arm=args.arm,
                backbone='lerobot/smolvla_libero',
                weights_sha256=weights_sha,
                gpu=gpu_name,
                horizon=args.horizon,
                task_id=t_id,
                source_task=task_name,
                init=idx,
                seed=seed,
                cells=cells_out,
            )
            tmp_npz = scratch / f'{stem}.npz'
            tmp_json = scratch / f'{stem}.raw.json'
            np.savez(tmp_npz, **archive)
            tmp_json.write_text(json.dumps(doc, indent=2) + '\n', encoding='utf-8')
            os.replace(tmp_npz, raw_dir / f'{stem}.npz')
            os.replace(tmp_json, raw_dir / f'{stem}.raw.json')
            scratch.rmdir()
    return 0


def run_clean_retention_mode(args) -> int:
    import torch
    from libero.libero import benchmark as libero_bench
    from libero.libero.envs import OffScreenRenderEnv
    from libero.libero.benchmark.vla_adapters import make_vla_observation

    gpu = os.environ['CUDA_VISIBLE_DEVICES']
    assert gpu.isdigit() and gpu == os.environ['MUJOCO_EGL_DEVICE_ID']
    ckpt_dir = Path(args.checkpoint).resolve()
    weights_sha = sha256_file(ckpt_dir / 'model.safetensors')
    policy = load_smolvla(ckpt_dir, args.horizon)
    gpu_name = torch.cuda.get_device_name()

    _, ev, _, _, _ = _sim()
    bench_dict = libero_bench.get_benchmark_dict()
    t0 = time.perf_counter()
    records = []
    by_suite = {}

    for suite in SUITES:
        suite_obj = bench_dict[suite]()
        max_steps = TASK_MAX_STEPS[suite]
        s_ok = 0
        s_tot = 0
        for tid in range(suite_obj.n_tasks):
            task = suite_obj.get_task(tid)
            tname = task.name
            if suite == 'libero_object' and tname in SEALED_SOURCE_TASKS:
                continue
            assert_clean_task_unsealed(suite, tname)
            bddl_file = str(ev.LIB / 'bddl_files' / task.problem_folder / task.bddl_file)
            init_states = suite_obj.get_task_init_states(tid)
            env = OffScreenRenderEnv(
                bddl_file_name=bddl_file,
                camera_heights=256,
                camera_widths=256,
                render_gpu_device_id=int(gpu),
            )
            try:
                for seed_idx in range(args.clean_seeds):
                    ep_seed = 60300 + 1000 * SUITES.index(suite) + 10 * tid + seed_idx
                    env.seed(seed_idx)
                    env.reset()
                    obs = env.set_init_state(init_states[seed_idx])
                    for _ in range(10):
                        obs, _, _, _ = env.step([0.0, 0.0, 0.0, 0.0, 0.0, 0.0, -1.0])
                    random.seed(ep_seed)
                    np.random.seed(ep_seed)
                    torch.manual_seed(ep_seed)
                    torch.cuda.manual_seed_all(ep_seed)
                    policy.reset()

                    success = False
                    steps_used = max_steps
                    for step in range(1, max_steps + 1):
                        vla_obs = make_vla_observation(obs, task.language)
                        act = np.asarray(policy.predict(vla_obs), dtype=np.float32).copy()
                        obs, _, done, _ = env.step(act.tolist())
                        if done:
                            success = True
                            steps_used = step
                            break
                    s_ok += int(success)
                    s_tot += 1
                    records.append(dict(
                        suite=suite,
                        task_name=tname,
                        seed_idx=seed_idx,
                        success=bool(success),
                        steps=int(steps_used),
                    ))
            finally:
                env.close()
        by_suite[suite] = dict(success=s_ok, total=s_tot, sr=round(s_ok / max(1, s_tot), 4))
        print(f'[{args.arm} clean] {suite}: {s_ok}/{s_tot} ({100.0 * s_ok / max(1, s_tot):.1f}%)', flush=True)

    tot_ok = sum(v['success'] for v in by_suite.values())
    tot_n = sum(v['total'] for v in by_suite.values())
    assert tot_n == 37 * args.clean_seeds, (tot_n, 37 * args.clean_seeds)

    out = dict(
        schema='claude-003-clean-retention-v1',
        arm=args.arm,
        weights_sha256=weights_sha,
        horizon=args.horizon,
        gpu=gpu_name,
        sealed_holdout_tasks_excluded=sorted(SEALED_SOURCE_TASKS),
        sealed_holdout_touched=False,
        unsealed_tasks=37,
        seeds_per_task=args.clean_seeds,
        overall=dict(success=tot_ok, total=tot_n, sr=round(tot_ok / max(1, tot_n), 4)),
        by_suite=by_suite,
        elapsed_s=round(time.perf_counter() - t0, 2),
    )
    out_path = Path(args.clean_out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, indent=2) + '\n', encoding='utf-8')
    print(f'[{args.arm} clean DONE] overall={tot_ok}/{tot_n} ({100.0 * tot_ok / tot_n:.2f}%)', flush=True)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--eval-mode', required=True, choices=('diagnostic', 'clean_retention'))
    parser.add_argument('--arm', required=True)
    parser.add_argument('--checkpoint', required=True)
    parser.add_argument('--horizon', type=int, default=10)
    parser.add_argument('--work-dir', default='.')
    parser.add_argument('--groups', nargs='*', default=[])
    parser.add_argument('--clean-seeds', type=int, default=5)
    parser.add_argument('--clean-out', default='')
    args = parser.parse_args()
    if args.eval_mode == 'diagnostic':
        return run_diagnostic_mode(args)
    assert args.clean_out, '--clean-out required for clean_retention'
    return run_clean_retention_mode(args)


if __name__ == '__main__':
    raise SystemExit(main())
