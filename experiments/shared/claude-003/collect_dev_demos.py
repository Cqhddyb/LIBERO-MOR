"""Collect strictly dev-only (tasks 0-2) verified oracle repair demos for Stage 8 (claude-003).

Produces three matched-count (120 verified episodes each) datasets:
- D_cf_lang:     3 dev tasks x 20 passing init states x 2 cells (original_A, original_B) = 120 eps
- D_swap_ground: 3 dev tasks x 10 passing init states x 4 cells (original_A/B, swapped_A/B) = 120 eps
- D_drop_recov:  3 dev tasks x 10 passing init states x 4 cells post-drop (t=131..end, confirmed=1) = 120 eps

Strictly rejects any task outside DEV_TASKS = (0, 1, 2). Diagnostic tasks (3-6) and reserved
holdout tasks (7-9) are never loaded, rendered, or rolled out.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time

import numpy as np

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(SHARED / 'codex-003'))
sys.path.insert(0, str(SHARED / 'codex-004'))
sys.path.insert(0, str(SHARED / 'codex-006'))
sys.path.insert(0, str(SHARED / 'codex-002'))

DEV_TASKS = (0, 1, 2)
DIAGNOSTIC_TASKS = (3, 4, 5, 6)
SEALED_TASKS = (7, 8, 9)
DEV_TASK_NAMES = (
    'pick_up_the_alphabet_soup_and_place_it_in_the_basket',
    'pick_up_the_bbq_sauce_and_place_it_in_the_basket',
    'pick_up_the_butter_and_place_it_in_the_basket',
)
CELLS_ORIG = ('original_A', 'original_B')
CELLS_ALL = ('original_A', 'original_B', 'swapped_A', 'swapped_B')


def assert_dev_only(task_id: int, task_name: str | None = None) -> None:
    if task_id in SEALED_TASKS:
        raise ValueError(f'Task {task_id} is in sealed reserved holdout (7-9)')
    if task_id in DIAGNOSTIC_TASKS:
        raise ValueError(f'Task {task_id} is in unseen diagnostic split (3-6); dev-only collection refused')
    if task_id not in DEV_TASKS:
        raise ValueError(f'Task {task_id} is not in DEV_TASKS {DEV_TASKS}')
    if task_name is not None and task_name not in DEV_TASK_NAMES:
        raise ValueError(f'Task name {task_name!r} is not a dev task')


def quat2axisangle(quat: np.ndarray) -> np.ndarray:
    q = np.asarray(quat, dtype=np.float64).reshape(-1).copy()
    if q.size < 4:
        return np.zeros(3, dtype=np.float32)
    q[3] = np.clip(q[3], -1.0, 1.0)
    den = np.sqrt(max(0.0, 1.0 - q[3] * q[3]))
    if den < 1e-8:
        return np.zeros(3, dtype=np.float32)
    return ((q[:3] * 2.0 * np.arccos(q[3])) / den).astype(np.float32)


def build_state8_from_obs(obs: dict) -> np.ndarray:
    pos = np.asarray(obs['robot0_eef_pos'], dtype=np.float32).reshape(3)
    quat = np.asarray(obs['robot0_eef_quat'], dtype=np.float32).reshape(4)
    grip = np.asarray(obs['robot0_gripper_qpos'], dtype=np.float32).reshape(2)
    aa = np.zeros(3, dtype=np.float32) if float(np.linalg.norm(quat)) < 1e-8 else quat2axisangle(quat)
    return np.concatenate([pos, aa, grip], axis=0).astype(np.float32)


def pack_obs(obs: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    # Match lerobot_libero_mmap and SmolVLALiberoPolicy upright LIBERO 180-deg flip convention.
    img1 = np.ascontiguousarray(obs['agentview_image'][::-1, ::-1], dtype=np.uint8)
    img2 = np.ascontiguousarray(obs['robot0_eye_in_hand_image'][::-1, ::-1], dtype=np.uint8)
    st8 = build_state8_from_obs(obs)
    return img1, img2, st8


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sim():
    import audit
    import check_layouts
    import oracle
    from scoring import score_trace
    import verify

    return audit, check_layouts, oracle, score_trace, verify


def setup_scene(env, source_vec: np.ndarray, row: dict, init_idx: int, layout: str):
    audit, _, _, _, _ = _sim()
    names = (row['A'], row['B'])
    off, ids = audit.target_addresses(env.sim.model._model, names)
    state = source_vec.copy()
    xy = 1 + off[:, None] + np.arange(2)
    if layout == 'swapped':
        state[xy] = source_vec[xy[::-1]]
    env.seed(int(init_idx))
    env.reset()
    env.set_wait_phase(True)
    env.set_init_state(state)
    obs = None
    for t in range(11):
        if t:
            obs, _, done, _ = env.step(np.array([0.0] * 6 + [-1.0], dtype=np.float32))
            if done:
                return None, None
            if t == 10:
                env.set_wait_phase(False)
                obs = env.on_wait_complete(obs)
        env.sim.forward()
        try:
            audit.healthy(env)
        except AssertionError:
            return None, None
        if any(audit.inside(env, n) for n in names):
            return None, None
    return obs, ids


def run_recorded_oracle(env, obs_start: dict, row: dict, ids, *, stop_at_t: int | None = None):
    """Execute codex-004 oracle while recording exact (obs_t, action_t) pairs before env.step."""
    from scipy.spatial.transform import Rotation

    audit, _, oracle, score_trace, _ = _sim()
    m, d = env.sim.model._model, env.sim.data._data
    site = env.env.robots[0].eef_site_id
    target = row['target']
    a_name, b_name = row['A'], row['B']
    body = ids[int(target == b_name)]
    other = b_name if target == a_name else a_name
    bin_site = m.site('basket_1_contain_region').id
    grasp, orient, _, _ = oracle.grasp_pose(m, d, body)
    start_z = float(d.xpos[body, 2])
    high = 0.264
    contacts = oracle.Fingers(env)

    imgs1, imgs2, states, actions = [], [], [], []
    traces = []
    held_t = lifted_t = carried_t = None
    still = 0
    obs = obs_start
    t = 0

    for phase, count in oracle.PHASES.items():
        goal = grasp.copy()
        if phase == 'approach':
            goal[2] += 0.135
        if phase == 'lift':
            goal[2] = high
        if phase in ('carry', 'lower', 'release', 'retreat', 'settle'):
            goal[:2] = d.site_xpos[bin_site, :2]
            goal[2] = high if phase in ('carry', 'retreat', 'settle') else 0.155
        close = phase in ('close', 'lift', 'carry', 'lower')
        for _ in range(count):
            delta = (goal - d.site_xpos[site]) / 0.05
            current = Rotation.from_matrix(d.site_xmat[site].reshape(3, 3))
            rot = (orient * current.inv()).as_rotvec() / 0.5
            action = np.r_[np.clip(delta, -0.80, 0.80), np.clip(rot, -0.6, 0.6), 1.0 if close else -1.0].astype(np.float32)

            i1, i2, st8 = pack_obs(obs)
            imgs1.append(i1)
            imgs2.append(i2)
            states.append(st8)
            actions.append(action)

            obs, _, _, _ = env.step(action.copy())
            env.sim.forward()
            try:
                audit.healthy(env)
            except AssertionError:
                return dict(ok=False, reason='unhealthy')
            t += 1
            mask, stable = contacts.observe()
            dz = float(d.xpos[body, 2]) - start_z
            if target in stable:
                held_t = held_t or t
                if dz >= 0.050:
                    lifted_t = lifted_t or t
                    if np.linalg.norm(d.xpos[body, :2] - d.site_xpos[bin_site, :2]) <= 0.050:
                        carried_t = carried_t or t
            now = (audit.inside(env, target), audit.inside(env, other))
            traces.append(now)
            still = still + 1 if now[0] and not mask and phase in ('release', 'retreat', 'settle') else 0

            if stop_at_t is not None and t == stop_at_t:
                return dict(
                    ok=bool(target in stable and dz >= 0.050 and not any(now)),
                    obs=obs,
                    z_now=float(d.xpos[body, 2]),
                    body=body,
                    contacts=contacts,
                    target=target,
                    other=other,
                )

    trace = score_trace(traces, oracle.HORIZON)
    passed = bool(
        trace['complete']
        and held_t is not None
        and lifted_t is not None
        and carried_t is not None
        and still >= 10
        and trace['window_final'] == 'new_only'
    )
    if not passed:
        return dict(ok=False, reason='oracle_failed', settled=still)

    return dict(
        ok=True,
        image=np.stack(imgs1, axis=0),
        image2=np.stack(imgs2, axis=0),
        state=np.stack(states, axis=0),
        action=np.stack(actions, axis=0),
        settled_frames=still,
    )


def run_recorded_drop_recovery(env, obs_start: dict, row: dict, ids):
    """Run lift to t=110, force E4-static drop (111..130), confirm slip, then record oracle recovery (131..end)."""
    audit, _, _, _, _ = _sim()
    pre = run_recorded_oracle(env, obs_start, row, ids, stop_at_t=110)
    if not pre['ok']:
        return dict(ok=False, reason='lift_prefix_failed')

    obs = pre['obs']
    z110 = pre['z_now']
    body = pre['body']
    contacts = pre['contacts']
    target, other = pre['target'], pre['other']
    d = env.sim.data._data
    drop_action = np.array([0.0, 0.0, 0.0, 0.0, 0.0, 0.0, -1.0], dtype=np.float32)
    tail_masks = []
    for _ in range(20):
        obs, _, _, _ = env.step(drop_action.copy())
        env.sim.forward()
        try:
            audit.healthy(env)
        except AssertionError:
            return dict(ok=False, reason='drop_unhealthy')
        mask, _ = contacts.observe()
        if audit.inside(env, target) or audit.inside(env, other):
            return dict(ok=False, reason='entered_during_drop')
        tail_masks.append(mask)

    drop_dz = z110 - float(d.xpos[body, 2])
    confirmed = bool(drop_dz >= 0.050 and all(target not in m for m in tail_masks[-5:]))
    if not confirmed:
        return dict(ok=False, reason=f'unconfirmed_drop_dz={drop_dz:.4f}')

    # Record ONLY post-drop recovery actions starting from t=130 observation.
    rec = run_recorded_oracle(env, obs, row, ids, stop_at_t=None)
    if rec['ok']:
        rec['drop_dz_mm'] = round(1000.0 * drop_dz, 2)
    return rec


def save_episode_npz(out_dir: Path, filename: str, ep: dict) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / filename
    np.savez_compressed(
        path,
        image=ep['image'],
        image2=ep['image2'],
        state=ep['state'],
        action=ep['action'],
    )
    return dict(
        file=filename,
        frames=int(ep['action'].shape[0]),
        settled_frames=int(ep['settled_frames']),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description='Collect dev-only (tasks 0-2) Stage 8 oracle repair demos.')
    parser.add_argument('--out-root', required=True, help='Private output directory for D_cf_lang, D_swap_ground, D_drop_recov')
    parser.add_argument('--summary-out', required=True, help='Compact public summary JSON path')
    parser.add_argument('--cf-inits-per-task', type=int, default=20)
    parser.add_argument('--swap-inits-per-task', type=int, default=10)
    parser.add_argument('--drop-inits-per-task', type=int, default=10)
    parser.add_argument('--gpu-id', type=int, default=0)
    args = parser.parse_args()

    t0 = time.perf_counter()
    audit, check_layouts, _, _, verify = _sim()
    table = verify.read(SHARED / 'codex-004/physical_v1.csv')
    all_tasks = sorted({r['source_task'] for r in table})
    assert all_tasks[:3] == list(DEV_TASK_NAMES), all_tasks[:3]

    out_root = Path(args.out_root).resolve()
    pools = {
        'D_cf_lang': dict(dir=out_root / 'D_cf_lang', episodes=[]),
        'D_swap_ground': dict(dir=out_root / 'D_swap_ground', episodes=[]),
        'D_drop_recov': dict(dir=out_root / 'D_drop_recov', episodes=[]),
    }

    for task_id in DEV_TASKS:
        task_name = all_tasks[task_id]
        assert_dev_only(task_id, task_name)
        base_rows = {
            r['cell']: r
            for r in table
            if verify.key(r)[:2] == (task_name, 0)
        }
        assert set(base_rows) == set(CELLS_ALL)
        assert all(r['split'] == 'dev' for r in base_rows.values())
        source_states, _ = audit.read_source(task_name, base_rows['original_A'])
        n_states = len(source_states)
        print(f'[task {task_id}] {task_name}: {n_states} source init states available', flush=True)

        env = check_layouts.ControlEnv(
            bddl_file_name=str(audit.LIB / 'bddl_files/libero_object' / (task_name + '.bddl')),
            use_camera_obs=True,
            has_renderer=False,
            has_offscreen_renderer=True,
            hard_reset=False,
            control_freq=20,
            camera_names=list(audit.CAMERAS),
            camera_heights=256,
            camera_widths=256,
            benchmark_distractor_pool=0,
            image_degradation='none',
            render_gpu_device_id=args.gpu_id,
        )
        try:
            cf_done = 0
            swap_done = 0
            drop_done = 0

            for init_idx in range(n_states):
                if (
                    cf_done >= args.cf_inits_per_task
                    and swap_done >= args.swap_inits_per_task
                    and drop_done >= args.drop_inits_per_task
                ):
                    break
                src_vec = source_states[init_idx]

                # 1. Collect original_A & original_B if needed by cf or swap
                orig_eps = {}
                if cf_done < args.cf_inits_per_task or swap_done < args.swap_inits_per_task:
                    ok_orig = True
                    for cell in CELLS_ORIG:
                        row = base_rows[cell]
                        obs0, ids = setup_scene(env, src_vec, row, init_idx, 'original')
                        if obs0 is None:
                            ok_orig = False
                            break
                        ep = run_recorded_oracle(env, obs0, row, ids)
                        if not ep['ok']:
                            ok_orig = False
                            break
                        orig_eps[cell] = ep
                    if ok_orig and cf_done < args.cf_inits_per_task:
                        for cell in CELLS_ORIG:
                            row = base_rows[cell]
                            fname = f't{task_id}_i{init_idx:02d}_{cell}.npz'
                            meta = save_episode_npz(pools['D_cf_lang']['dir'], fname, orig_eps[cell])
                            meta.update(
                                task_id=task_id,
                                source_task=task_name,
                                init_index=init_idx,
                                cell=cell,
                                target=row['target'],
                                task=row['instruction'],
                            )
                            pools['D_cf_lang']['episodes'].append(meta)
                        cf_done += 1

                    # 2. Collect swapped_A & swapped_B to complete 4-cell swap quartet
                    if ok_orig and swap_done < args.swap_inits_per_task:
                        swap_eps = dict(orig_eps)
                        ok_swap = True
                        for cell in ('swapped_A', 'swapped_B'):
                            row = base_rows[cell]
                            obs0, ids = setup_scene(env, src_vec, row, init_idx, 'swapped')
                            if obs0 is None:
                                ok_swap = False
                                break
                            ep = run_recorded_oracle(env, obs0, row, ids)
                            if not ep['ok']:
                                ok_swap = False
                                break
                            swap_eps[cell] = ep
                        if ok_swap:
                            for cell in CELLS_ALL:
                                row = base_rows[cell]
                                fname = f't{task_id}_i{init_idx:02d}_{cell}.npz'
                                meta = save_episode_npz(pools['D_swap_ground']['dir'], fname, swap_eps[cell])
                                meta.update(
                                    task_id=task_id,
                                    source_task=task_name,
                                    init_index=init_idx,
                                    cell=cell,
                                    target=row['target'],
                                    task=row['instruction'],
                                )
                                pools['D_swap_ground']['episodes'].append(meta)
                            swap_done += 1

                # 3. Collect 4-cell confirmed post-drop recovery quartet
                if drop_done < args.drop_inits_per_task:
                    drop_eps = {}
                    ok_drop = True
                    for cell in CELLS_ALL:
                        row = base_rows[cell]
                        layout = cell.split('_')[0]
                        obs0, ids = setup_scene(env, src_vec, row, init_idx, layout)
                        if obs0 is None:
                            ok_drop = False
                            break
                        ep = run_recorded_drop_recovery(env, obs0, row, ids)
                        if not ep['ok']:
                            ok_drop = False
                            break
                        drop_eps[cell] = ep
                    if ok_drop:
                        for cell in CELLS_ALL:
                            row = base_rows[cell]
                            fname = f't{task_id}_i{init_idx:02d}_{cell}.npz'
                            meta = save_episode_npz(pools['D_drop_recov']['dir'], fname, drop_eps[cell])
                            meta.update(
                                task_id=task_id,
                                source_task=task_name,
                                init_index=init_idx,
                                cell=cell,
                                target=row['target'],
                                task=row['instruction'],
                                drop_dz_mm=drop_eps[cell]['drop_dz_mm'],
                            )
                            pools['D_drop_recov']['episodes'].append(meta)
                        drop_done += 1

            print(
                f'[task {task_id} DONE] cf_inits={cf_done}/{args.cf_inits_per_task} '
                f'swap_inits={swap_done}/{args.swap_inits_per_task} '
                f'drop_inits={drop_done}/{args.drop_inits_per_task}',
                flush=True,
            )
            assert cf_done == args.cf_inits_per_task, (task_id, cf_done)
            assert swap_done == args.swap_inits_per_task, (task_id, swap_done)
            assert drop_done == args.drop_inits_per_task, (task_id, drop_done)
        finally:
            env.close()

    pool_summaries = {}
    for name, info in pools.items():
        manifest = {
            'schema': 'claude-003-dev-demo-manifest-v1',
            'pool': name,
            'dev_tasks_only': list(DEV_TASKS),
            'sealed_holdout_touched': False,
            'diagnostic_tasks_touched': False,
            'num_episodes': len(info['episodes']),
            'total_frames': sum(int(e['frames']) for e in info['episodes']),
            'episodes': info['episodes'],
        }
        m_bytes = (json.dumps(manifest, indent=2) + '\n').encode('utf-8')
        (info['dir'] / 'manifest.json').write_bytes(m_bytes)
        by_cell = {}
        for e in info['episodes']:
            by_cell[e['cell']] = by_cell.get(e['cell'], 0) + 1
        pool_summaries[name] = {
            'num_episodes': manifest['num_episodes'],
            'total_frames': manifest['total_frames'],
            'mean_frames_per_ep': round(manifest['total_frames'] / max(1, manifest['num_episodes']), 2),
            'by_cell': by_cell,
            'task_ids': sorted({int(e['task_id']) for e in info['episodes']}),
            'manifest_sha256': sha256_bytes(m_bytes),
        }

    summary = {
        'schema': 'claude-003-demo-collection-summary-v1',
        'accepted': True,
        'dev_tasks': list(DEV_TASKS),
        'dev_task_names': list(DEV_TASK_NAMES),
        'diagnostic_tasks_touched': False,
        'sealed_holdout_tasks': list(SEALED_TASKS),
        'sealed_holdout_touched': False,
        'elapsed_s': round(time.perf_counter() - t0, 2),
        'pools': pool_summaries,
    }
    sum_path = Path(args.summary_out)
    sum_path.parent.mkdir(parents=True, exist_ok=True)
    sum_path.write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(summary, indent=2), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
