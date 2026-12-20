"""Collect tail-trimmed, sealed-prompt-free dev-only (tasks 0-2) demos for Stage 8 claude-004.

Fixes the two trajectory-level confounds identified in claude-003:
1. Post-release hover trimming (trim_settled_tail=10): truncates oracle trajectories immediately once
   the target has settled contact-free inside the basket for 10 consecutive frames (~200 frames instead
   of 235), matching human teleop release cadence (~153 frames) and preventing static zero-action tails.
2. Full-prefix causal drop recovery (D_full_drop_trim): concatenates the normal t=0..110 approach/grasp/lift
   prefix with the post-drop t=131..still==10 autonomous regrasp/place recovery segment (skipping the external
   111..130 forced-open perturbation actions), keeping t=0 far-field approach states in-distribution.
3. Sealed-prompt double isolation (exclude_sealed_prompts=True): skips counterfactual cells in dev tasks 0 & 2
   whose distractor instruction names a sealed holdout object (orange_juice, salad_dressing, tomato_sauce),
   yielding 80 balanced episodes per pool (task 0: 20, task 1: 40, task 2: 20; 40 original + 40 swapped).
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

import numpy as np

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
sys.path.insert(0, str(SHARED / 'claude-003'))
sys.path.insert(0, str(SHARED / 'codex-003'))
sys.path.insert(0, str(SHARED / 'codex-004'))
sys.path.insert(0, str(SHARED / 'codex-006'))
sys.path.insert(0, str(SHARED / 'codex-002'))

from collect_dev_demos import (  # noqa: E402
    CELLS_ALL,
    DEV_TASK_NAMES,
    DEV_TASKS,
    SEALED_TASKS,
    assert_dev_only,
    pack_obs,
    setup_scene,
    sha256_bytes,
)

SEALED_PROMPT_STRINGS = frozenset({
    'pick up the orange juice and place it in the basket',
    'pick up the salad dressing and place it in the basket',
    'pick up the tomato sauce and place it in the basket',
})
SEALED_TARGET_PREFIXES = ('orange_juice', 'salad_dressing', 'tomato_sauce')


def is_sealed_prompt_or_target(instruction: str, target_body: str = '') -> bool:
    inst = instruction.strip().lower()
    if inst in SEALED_PROMPT_STRINGS:
        return True
    t = target_body.strip().lower()
    return any(t.startswith(p) or p.replace('_', ' ') in inst for p in SEALED_TARGET_PREFIXES)


def trim_or_concat_prefix(prefix: dict, recovery: dict) -> dict:
    """Concatenate recorded (t=0..110) prefix with recorded (t=131..still==10) post-drop recovery."""
    return dict(
        ok=True,
        image=np.concatenate([prefix['image'], recovery['image']], axis=0),
        image2=np.concatenate([prefix['image2'], recovery['image2']], axis=0),
        state=np.concatenate([prefix['state'], recovery['state']], axis=0),
        action=np.concatenate([prefix['action'], recovery['action']], axis=0),
        prefix_frames=int(prefix['action'].shape[0]),
        recovery_frames=int(recovery['action'].shape[0]),
        settled_frames=int(recovery['settled_frames']),
    )


def _sim():
    import audit
    import check_layouts
    import oracle
    from scoring import score_trace
    import verify

    return audit, check_layouts, oracle, score_trace, verify


def run_recorded_oracle_trimmed(
    env,
    obs_start: dict,
    row: dict,
    ids,
    *,
    stop_at_t: int | None = None,
    trim_settled_frames: int = 10,
):
    """Execute codex-004 oracle and truncate immediately once still >= trim_settled_frames."""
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
    early_settled = False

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
                ok_pre = bool(target in stable and dz >= 0.050 and not any(now))
                return dict(
                    ok=ok_pre,
                    obs=obs,
                    z_now=float(d.xpos[body, 2]),
                    body=body,
                    contacts=contacts,
                    target=target,
                    other=other,
                    image=np.stack(imgs1, axis=0),
                    image2=np.stack(imgs2, axis=0),
                    state=np.stack(states, axis=0),
                    action=np.stack(actions, axis=0),
                )

            if stop_at_t is None and trim_settled_frames > 0 and still >= trim_settled_frames and not now[1]:
                early_settled = True
                break
        if early_settled:
            break

    trace = score_trace(traces, len(traces))
    passed = bool(
        trace['complete']
        and held_t is not None
        and lifted_t is not None
        and carried_t is not None
        and still >= max(10, trim_settled_frames)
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


def run_recorded_full_drop_recovery_trimmed(env, obs_start: dict, row: dict, ids, *, trim_settled_frames: int = 10):
    """Record t=0..110 normal lift prefix, force 111..130 drop (unrecorded), confirm slip, record 131..still==10."""
    audit, _, _, _, _ = _sim()
    pre = run_recorded_oracle_trimmed(env, obs_start, row, ids, stop_at_t=110, trim_settled_frames=trim_settled_frames)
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

    rec = run_recorded_oracle_trimmed(env, obs, row, ids, stop_at_t=None, trim_settled_frames=trim_settled_frames)
    if not rec['ok']:
        return rec
    merged = trim_or_concat_prefix(pre, rec)
    merged['drop_dz_mm'] = round(1000.0 * drop_dz, 2)
    return merged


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
    meta = dict(
        file=filename,
        frames=int(ep['action'].shape[0]),
        settled_frames=int(ep['settled_frames']),
    )
    if 'prefix_frames' in ep:
        meta['prefix_frames'] = int(ep['prefix_frames'])
        meta['recovery_frames'] = int(ep['recovery_frames'])
    return meta


def main() -> int:
    parser = argparse.ArgumentParser(description='Collect tail-trimmed, sealed-prompt-free dev (0-2) repair demos.')
    parser.add_argument('--out-root', required=True)
    parser.add_argument('--summary-out', required=True)
    parser.add_argument('--inits-per-task', type=int, default=10)
    parser.add_argument('--trim-settled-frames', type=int, default=10)
    parser.add_argument('--tasks', type=int, nargs='*', default=[0, 1, 2])
    parser.add_argument('--gpu-id', type=int, default=0)
    args = parser.parse_args()

    t0 = time.perf_counter()
    audit, check_layouts, _, _, verify = _sim()
    table = verify.read(SHARED / 'codex-004/physical_v1.csv')
    all_tasks = sorted({r['source_task'] for r in table})
    assert all_tasks[:3] == list(DEV_TASK_NAMES), all_tasks[:3]

    for tid in args.tasks:
        assert_dev_only(tid, all_tasks[tid])

    out_root = Path(args.out_root).resolve()
    pools = {
        'D_swap_trim': dict(dir=out_root / 'D_swap_trim', episodes=[]),
        'D_full_drop_trim': dict(dir=out_root / 'D_full_drop_trim', episodes=[]),
    }

    for task_id in args.tasks:
        task_name = all_tasks[task_id]
        assert_dev_only(task_id, task_name)
        base_rows = {
            r['cell']: r
            for r in table
            if verify.key(r)[:2] == (task_name, 0)
        }
        assert set(base_rows) == set(CELLS_ALL)
        assert all(r['split'] == 'dev' for r in base_rows.values())

        allowed_cells = [
            c for c in CELLS_ALL
            if not is_sealed_prompt_or_target(base_rows[c]['instruction'], base_rows[c]['target'])
        ]
        assert allowed_cells, f'No unsealed cells for task {task_id}'

        source_states, _ = audit.read_source(task_name, base_rows['original_A'])
        n_states = len(source_states)
        print(f'[task {task_id}] {task_name}: allowed_cells={allowed_cells} ({n_states} inits)', flush=True)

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
            done_inits = 0
            for init_idx in range(n_states):
                if done_inits >= args.inits_per_task:
                    break
                src_vec = source_states[init_idx]
                swap_eps = {}
                drop_eps = {}
                ok_all = True

                for cell in allowed_cells:
                    row = base_rows[cell]
                    layout = cell.split('_')[0]
                    obs0, ids = setup_scene(env, src_vec, row, init_idx, layout)
                    if obs0 is None:
                        ok_all = False
                        break
                    ep_s = run_recorded_oracle_trimmed(
                        env, obs0, row, ids, trim_settled_frames=args.trim_settled_frames
                    )
                    if not ep_s['ok']:
                        ok_all = False
                        break
                    swap_eps[cell] = ep_s

                    obs1, ids1 = setup_scene(env, src_vec, row, init_idx, layout)
                    if obs1 is None:
                        ok_all = False
                        break
                    ep_d = run_recorded_full_drop_recovery_trimmed(
                        env, obs1, row, ids1, trim_settled_frames=args.trim_settled_frames
                    )
                    if not ep_d['ok']:
                        ok_all = False
                        break
                    drop_eps[cell] = ep_d

                if not ok_all:
                    continue

                for cell in allowed_cells:
                    row = base_rows[cell]
                    fname = f't{task_id}_i{init_idx:02d}_{cell}.npz'
                    ms = save_episode_npz(pools['D_swap_trim']['dir'], fname, swap_eps[cell])
                    ms.update(
                        task_id=task_id,
                        source_task=task_name,
                        init_index=init_idx,
                        cell=cell,
                        target=row['target'],
                        task=row['instruction'],
                    )
                    pools['D_swap_trim']['episodes'].append(ms)

                    md = save_episode_npz(pools['D_full_drop_trim']['dir'], fname, drop_eps[cell])
                    md.update(
                        task_id=task_id,
                        source_task=task_name,
                        init_index=init_idx,
                        cell=cell,
                        target=row['target'],
                        task=row['instruction'],
                        drop_dz_mm=drop_eps[cell]['drop_dz_mm'],
                    )
                    pools['D_full_drop_trim']['episodes'].append(md)

                done_inits += 1

            print(f'[task {task_id} DONE] paired_inits={done_inits}/{args.inits_per_task}', flush=True)
            assert done_inits == args.inits_per_task, (task_id, done_inits)
        finally:
            env.close()

    pool_summaries = {}
    for name, info in pools.items():
        for e in info['episodes']:
            assert not is_sealed_prompt_or_target(e['task'], e['target']), e
        manifest = {
            'schema': 'claude-004-dev-demo-manifest-v1',
            'pool': name,
            'dev_tasks_only': sorted({int(e['task_id']) for e in info['episodes']}),
            'sealed_holdout_touched': False,
            'diagnostic_tasks_touched': False,
            'sealed_prompt_strings_present': False,
            'trim_settled_frames': args.trim_settled_frames,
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
            'sealed_prompt_strings_present': False,
            'manifest_sha256': sha256_bytes(m_bytes),
        }

    summary = {
        'schema': 'claude-004-demo-collection-summary-v1',
        'accepted': True,
        'dev_tasks': list(args.tasks),
        'dev_task_names': [all_tasks[t] for t in args.tasks],
        'diagnostic_tasks_touched': False,
        'sealed_holdout_tasks': list(SEALED_TASKS),
        'sealed_holdout_touched': False,
        'sealed_prompt_strings_present': False,
        'trim_settled_frames': args.trim_settled_frames,
        'elapsed_s': round(time.perf_counter() - t0, 2),
        'pools': pool_summaries,
    }
    summary_path = Path(args.summary_out).resolve()
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
    print('CLAUDE004_DEMO_COLLECTION_COMPLETE', json.dumps(pool_summaries), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
