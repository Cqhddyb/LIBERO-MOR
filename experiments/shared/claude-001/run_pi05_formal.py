"""Formal Stage 5/6 pi0.5 diagnostic evaluation runner (tasks 3-6, tasks 7-9 sealed).

Evaluates 4-cell counterfactual quartets (original_A, original_B, swapped_A, swapped_B):
- init 0..2 (12 quartets = 48 cells): E0 (280 steps), E1 (cut=36, 244 steps), E4-static (cut=130, 235 steps)
- init 3..9 (28 quartets = 112 cells): E0 (280 steps)

All trajectories are archived atomically per quartet and require independent CPU replay before publication.
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
ROOT = SHARED.parents[1]
sys.path.insert(0, str(SHARED / 'codex-021'))
sys.path.insert(0, str(SHARED / 'codex-010'))

from pi_worker import Pi, sha  # noqa: E402
from handoff import Observer, ev, oracle, pixels  # noqa: E402

CELLS = ('original_A', 'original_B', 'swapped_A', 'swapped_B')
DIAGNOSTIC_TASKS = (3, 4, 5, 6)
SEALED_TASKS = (7, 8, 9)
CORE_PROBES = {'E0': (0, 280), 'E1': (36, 244), 'E4-static': (130, 235)}
EXT_PROBES = {'E0': (0, 280)}
EX_TEMPFAIL = 75


def sorted_tasks() -> list[str]:
    table = ev.read(ev.BASE / 'physical_v1.csv')
    return sorted({r['source_task'] for r in table})


def assert_diagnostic_scope(task_id: int, init_idx: int) -> None:
    if task_id in SEALED_TASKS:
        raise ValueError(f'Task {task_id} belongs to the sealed reserved holdout split (7-9)')
    if task_id not in DIAGNOSTIC_TASKS or not (0 <= init_idx <= 9):
        raise ValueError(f'Out-of-scope diagnostic pair: task={task_id}, init={init_idx}')


def check_gpu_available(index: str, allowed_pids: set[int] | None = None, avoid_locks: bool = True) -> None:
    allowed = allowed_pids or set()
    if avoid_locks:
        locks = [
            p for p in glob.glob(f'/tmp/*gpu_slot_guard_g{index}.lock')
            if os.path.exists(p)
        ]
        if locks:
            raise ChildProcessError(f'External slot lock present on GPU {index}: {len(locks)} lock file(s)')
    out = subprocess.check_output(
        ['nvidia-smi', '-i', index, '--query-compute-apps=pid', '--format=csv,noheader,nounits'],
        text=True,
    ).strip()
    pids = {int(line.strip()) for line in out.splitlines() if line.strip()}
    strangers = pids - allowed
    if strangers:
        raise ChildProcessError(f'GPU {index} has competing compute PIDs: {sorted(strangers)}')
    if not allowed:
        used_str, busy_str = subprocess.check_output(
            ['nvidia-smi', '-i', index, '--query-gpu=memory.used,utilization.gpu', '--format=csv,noheader,nounits'],
            text=True,
        ).strip().split(',')
        used, busy = int(used_str), int(busy_str)
        if used >= 256 or busy >= 5:
            raise ChildProcessError(f'GPU {index} not idle before load: memory={used} MiB, util={busy}%')


def verify_host_gates(work: Path, gpu: str) -> Path:
    expected = json.loads((SHARED / 'codex-020/sim_env_gate_5090.json').read_bytes())
    log = work / f'gate-{gpu}.log'
    assert log.is_file(), f'Missing 020 gate log for GPU {gpu}: {log}'
    g = json.loads(log.read_bytes().splitlines()[-1])
    assert g['gate_passed'] and expected['gate_passed'] and g['checks'] == expected['checks']
    assert g['versions'] == expected['versions'] and g['gpu_visible'] == gpu
    renderer = g['sim']['renderer']
    assert renderer == expected['renderer'], renderer
    assert g['python']['version'].split()[0] == expected['python']
    assert ev.torch.cuda.device_count() == 1 and ev.torch.cuda.get_device_name() in renderer
    assert g['sim']['state_sha256'] == expected['state_sha256']
    for k, label in zip(ev.INPUTS[:2], ['agentview', 'wrist'], strict=True):
        assert g['sim']['images1'][k]['sha256'] == expected[label + '_image_sha256']

    # Cross-task XML asset verification across all 12 audited codex-003 XML files.
    c3 = json.loads((SHARED / 'codex-003/summary.json').read_bytes())
    assert len(c3['xml_sha256']) >= 12
    for rel_xml, expected_digest in c3['xml_sha256'].items():
        assert sha(ev.LIB / 'assets' / rel_xml) == expected_digest, rel_xml

    trusted = ev.BASE / 'phase4-reference.npz'
    assert sha(trusted) == g['reference']['sha256'] == expected['reference_artifact']['sha256']
    return trusted


def load_group_spec(work: Path, task_id: int, init_idx: int) -> tuple[str, int, dict[str, tuple]]:
    assert_diagnostic_scope(task_id, init_idx)
    tasks = sorted_tasks()
    task_name = tasks[task_id]
    seed = 60100 + 100 * task_id + init_idx
    table = ev.read(ev.BASE / 'physical_v1.csv')
    rows = {r['cell']: r for r in table if ev.key(r)[:2] == (task_name, init_idx)}
    assert set(rows) == set(CELLS)
    for cell, row in rows.items():
        assert row['split'] == 'diagnostic' and row['physics'] == 'witnessed'
        assert row['target'] == row[cell[-1]]

    all_refs = ev.refs()
    source_states, _ = ev.read_source(task_name, rows['original_A'])
    source_vec = source_states[init_idx]

    old007_doc = json.loads((SHARED / f'codex-007/diagnostic/oft-{task_id}-{init_idx}.json').read_bytes())
    old007_rows = {r['cell']: r for r in old007_doc['rows']}
    assert set(old007_rows) == set(CELLS)

    is_core = init_idx <= 2
    old011_rows = {}
    prefixes = {}
    if is_core:
        gold = json.loads((SHARED / f'codex-011/diagnostic/oracle-{task_id}-{init_idx}-drop.json').read_bytes())
        assert gold['task'] == task_name and gold['index'] == init_idx
        old011_rows = {r['cell']: r for r in gold['rows']}
        assert set(old011_rows) == set(CELLS)
        npz_candidates = [
            work / f'oracle-{task_id}-{init_idx}-drop.npz',
            work.parent / f'phase11/diagnostic/oracle-{task_id}-{init_idx}-drop.npz',
            ROOT / f'phase11/diagnostic/oracle-{task_id}-{init_idx}-drop.npz',
        ]
        npz_path = next((p for p in npz_candidates if p.is_file()), None)
        assert npz_path is not None, f'Missing oracle drop archive for {task_id}:{init_idx}'
        with np.load(npz_path, allow_pickle=False) as archive:
            for cell in CELLS:
                prefix = archive[cell][:130].copy()
                assert prefix.shape == (130, 7) and prefix.dtype == np.float64
                assert np.isfinite(prefix).all() and np.abs(prefix).max() <= 1.0
                assert not prefix[110:, :6].any() and np.all(prefix[110:, 6] == -1.0)
                old = old011_rows[cell]
                assert old['seed'] == seed and old['target'] == rows[cell]['target']
                assert old['reference'] in ('pass', 'unstable_or_out', 'no_grasp'), old['reference']
                assert old['initial'] == old007_rows[cell]['handover_hash']
                assert old['inputs'] == old007_rows[cell]['input_hashes']
                for t in (36, 110, 130):
                    assert ev.digest(prefix[:t]) == old['checkpoints'][str(t)]['prefix']
                prefixes[cell] = prefix

    specs = {}
    for cell in CELLS:
        row = rows[cell]
        ref = all_refs[task_name, init_idx, cell.split('_')[0]]
        o7 = old007_rows[cell]
        assert o7['seed'] == seed and o7['target'] == row['target']
        specs[cell] = (row, ref, source_vec, o7, old011_rows.get(cell), prefixes.get(cell))
    return task_name, seed, specs


def make_camera_env(task_name: str, gpu_id: int):
    return ev.ControlEnv(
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
        render_gpu_device_id=gpu_id,
    )


def run_arm(env, cell_spec, vectors, policy: Pi | None, seed: int, arm: str, archive: dict, cell: str):
    from OpenGL import GL

    row, ref, source, o7, o11, prefix = cell_spec
    probes = CORE_PROBES if o11 is not None else EXT_PROBES
    cut, length = probes[arm]
    obs, initial, diff = ev.restore(env, ref, row, source, vectors)
    obs_hashes = pixels(obs)
    assert initial == o7['handover_hash'] and obs_hashes == o7['input_hashes']
    if o11 is not None:
        assert initial == o11['initial'] and obs_hashes == o11['inputs']

    renderer = GL.glGetString(GL.GL_RENDERER).decode()
    assert ev.torch.cuda.get_device_name() in renderer
    if policy is not None:
        assert policy.info['gpu'] in renderer
    assert list(env.sim._render_context_offscreen.vopt.geomgroup[:2]) == [0, 1]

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

    def advance(action: np.ndarray, t: int, track_first_grasp: bool):
        nonlocal obs, done_t, first_grasp, grasp_t
        obs, _, done, _ = env.step(action.copy())
        env.sim.forward()
        ev.healthy(env)
        if done and done_t is None:
            done_t = t
        for key in ev.INPUTS[:2]:
            assert obs[key].shape == (256, 256, 3) and obs[key].dtype == np.uint8
        for key, n in zip(ev.INPUTS[2:], (3, 4, 2), strict=True):
            assert obs[key].shape == (n,) and np.isfinite(obs[key]).all()
        states.update(np.asarray(env.get_sim_state(), dtype='<f8').tobytes())
        mask, held = detector.observe()
        if track_first_grasp and held and grasp_t is None:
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
            mask, held, inside_pair = advance(a, t, track_first_grasp=False)
            if t >= 111:
                assert not any(inside_pair)
            if t not in (36, 110, 130):
                continue
            pt = o11['checkpoints'][str(t)]
            assert ev.state_hash(env.get_sim_state()) == pt['state'] and pixels(obs) == pt['inputs'], (cell, arm, t)
            assert hashlib.sha256(json.dumps(observer.runs).encode()).hexdigest() == pt['events']
            checkpoints[str(t)] = pt['state']
            if t == 36:
                delta = d.site_xpos[observer.hand] - grasp_xyz
                assert np.linalg.norm(delta[:2]) <= 0.030 and 0.100 <= delta[2] <= 0.170
                assert not mask and not any(inside_pair)
            if t == 110:
                z110 = float(d.xpos[body, 2])
                assert target in held and z110 - observer.z[j] >= 0.050 and not any(inside_pair)
            if t == 130:
                assert z110 is not None and z110 - d.xpos[body, 2] >= 0.050
                assert all(target not in m for m in contacts[-5:])

    handoff_inputs = pixels(obs)
    if policy is None:
        return checkpoints

    before = policy.reset(seed)
    assert before == (1 if cut == 130 else 0), (cell, arm, before)
    actions, chunks, queue = [], [], []
    for k in range(length):
        a, remaining, chunk = policy.step(obs, row['instruction'])
        assert (chunk is not None) == (k % 5 == 0) and remaining == 4 - (k % 5)
        if chunk is not None:
            native = np.asarray(chunk, dtype=np.float32)
            assert native.shape == (10, 7) and np.isfinite(native).all()
            chunks.append(native)
        assert a.shape == (7,) and np.isfinite(a).all() and np.abs(a).max() <= 1.0
        np.testing.assert_array_equal(a, np.clip(chunks[-1][k % 5], -1.0, 1.0))
        actions.append(a)
        queue.append(remaining)
        advance(a, cut + k + 1, track_first_grasp=True)

    sent = np.stack(actions)
    raw = np.stack(chunks)
    archive[f'{cell}__{arm}'] = sent
    archive[f'{cell}__{arm}_chunks'] = raw
    return dict(
        cut=cut,
        steps=length,
        initial=initial,
        max_abs=diff,
        inputs=handoff_inputs,
        checkpoints=checkpoints,
        oracle_reference=o11['reference'] if o11 is not None else None,
        queue_before_reset=before,
        queue_after_reset=0,
        calls=len(raw),
        queue=ev.digest(np.uint8(queue)),
        clipped_sent=int(np.sum(np.abs(raw[:, :5].reshape(-1, 7)[:length]) > 1.0)),
        first_action=sent[0].tolist(),
        first_chunk_sent=ev.digest(sent[:5]),
        first_chunk_native=ev.digest(raw[0]),
        chunks=ev.digest(raw),
        actions=ev.digest(sent),
        states=states.hexdigest(),
        source_done=done_t,
        first_grasp=first_grasp,
        grasp_t=grasp_t,
        events=observer.runs,
        contacts=contacts,
    )


def run_groups(work: Path, specs: list[str], prefix_only: bool, avoid_locks: bool) -> int:
    gpu = os.environ['CUDA_VISIBLE_DEVICES']
    assert gpu.isdigit() and gpu == os.environ['MUJOCO_EGL_DEVICE_ID']
    work.mkdir(parents=True, exist_ok=True)
    raw_dir = work / 'raw'
    raw_dir.mkdir(parents=True, exist_ok=True)

    try:
        check_gpu_available(gpu, allowed_pids=set(), avoid_locks=avoid_locks)
    except ChildProcessError as exc:
        print(f'[skip-gpu-{gpu}] {exc}', flush=True)
        return EX_TEMPFAIL

    trusted = verify_host_gates(work, gpu)

    if prefix_only:
        with np.load(trusted, allow_pickle=False) as vectors:
            for spec in specs:
                t_id, idx = map(int, spec.split(':'))
                task_name, seed, cell_specs = load_group_spec(work, t_id, idx)
                arm = 'E4-static' if idx <= 2 else 'E0'
                env = make_camera_env(task_name, int(gpu))
                try:
                    for cell in CELLS:
                        pts = run_arm(env, cell_specs[cell], vectors, None, seed, arm, {}, cell)
                        print(f'prefix-ok {t_id}:{idx} {cell} {sorted(pts)}', flush=True)
                finally:
                    env.close()
        return 0

    pending = []
    for spec in specs:
        t_id, idx = map(int, spec.split(':'))
        assert_diagnostic_scope(t_id, idx)
        if not (raw_dir / f'pi05-{t_id}-{idx}.raw.json').is_file():
            pending.append((t_id, idx))
    if not pending:
        print(f'[gpu-{gpu}] all requested groups already archived', flush=True)
        return 0

    policy = Pi()
    allowed = {os.getpid(), policy.proc.pid}
    try:
        with np.load(trusted, allow_pickle=False) as vectors:
            for t_id, idx in pending:
                dest_json = raw_dir / f'pi05-{t_id}-{idx}.raw.json'
                dest_npz = raw_dir / f'pi05-{t_id}-{idx}.npz'
                if dest_json.is_file() and dest_npz.is_file():
                    continue
                try:
                    check_gpu_available(gpu, allowed_pids=allowed, avoid_locks=avoid_locks)
                except ChildProcessError as exc:
                    print(f'[yield-gpu-{gpu}] before {t_id}:{idx}: {exc}', flush=True)
                    return EX_TEMPFAIL

                task_name, seed, cell_specs = load_group_spec(work, t_id, idx)
                probes = CORE_PROBES if idx <= 2 else EXT_PROBES
                scratch = Path(tempfile.mkdtemp(dir=raw_dir, prefix=f'incomplete-{t_id}-{idx}-'))
                archive = {}
                cells_out = {}
                env = make_camera_env(task_name, int(gpu))
                try:
                    for cell in CELLS:
                        row = cell_specs[cell][0]
                        arms_out = {}
                        for arm in probes:
                            arms_out[arm] = run_arm(env, cell_specs[cell], vectors, policy, seed, arm, archive, cell)
                        cells_out[cell] = dict(
                            cell=cell,
                            slot=row['target_slot'],
                            target=row['target'],
                            A=row['A'],
                            B=row['B'],
                            arms=arms_out,
                        )
                        e0 = arms_out['E0']
                        print(
                            f'[gpu-{gpu}] pi05 {t_id}:{idx} {cell} arms={list(probes)} '
                            f'first_grasp={e0["first_grasp"]}@{e0["grasp_t"]}',
                            flush=True,
                        )
                finally:
                    env.close()

                doc = dict(
                    schema='claude-001-pi05-raw-v1',
                    model=policy.info,
                    task_id=t_id,
                    source_task=task_name,
                    init=idx,
                    seed=seed,
                    tier='core_3probe' if idx <= 2 else 'stage5_e0_ext',
                    gpu_index=int(gpu),
                    reference=sha(trusted),
                    cells=[cells_out[c] for c in CELLS],
                )
                tmp_npz = scratch / 'actions.npz'
                tmp_json = scratch / 'record.json'
                np.savez_compressed(tmp_npz, **archive)
                tmp_json.write_text(json.dumps(doc, allow_nan=False) + '\n', encoding='utf-8')
                tmp_npz.replace(dest_npz)
                tmp_json.replace(dest_json)
                scratch.rmdir()
                print(f'[gpu-{gpu}] archived pi05-{t_id}-{idx}', flush=True)
    finally:
        policy.close()
    return 0


def main() -> int:
    if not __debug__:
        raise RuntimeError('Assertions must remain enabled')
    p = argparse.ArgumentParser()
    p.add_argument('work', type=Path)
    p.add_argument('groups', nargs='+', help='task:init pairs in 3..6 and 0..9')
    p.add_argument('--prefix-check', action='store_true')
    p.add_argument('--no-avoid-locks', action='store_true')
    args = p.parse_args()
    return run_groups(args.work, args.groups, args.prefix_check, avoid_locks=not args.no_avoid_locks)


if __name__ == '__main__':
    raise SystemExit(main())
