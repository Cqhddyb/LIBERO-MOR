"""Collect strictly verified, 100% on-manifold closed-loop SmolVLA teacher rollouts on dev tasks 0-2.

Replaces off-manifold scripted codex-004 oracle action labels with smooth closed-loop Flow Matching
actions rolled out by repaired Stage 8 SmolVLA policies on dev tasks 0-2 only:
- mode='swap_e1':    hand off at E1 (t=36) to R2_swap_ground; record ONLY policy actions (t=37..still==10).
- mode='drop_recov': force confirmed E4-static drop (t=111..130), hand off at t=130 to R3_drop_recov;
                     record ONLY policy recovery actions (t=131..still==10).

Four-gate physical acceptance filter per trajectory:
1. audit.healthy(env) throughout rollout (zero physics instability).
2. Genuine grasp -> lift (>= 50 mm above start/post-drop z) -> carry (<= 50 mm to basket XY).
3. Strict basket settle: target inside basket, distractor outside, zero finger contact for 10 consecutive
   frames (still == 10 immediate truncation; zero idle hover tail).
4. Zero collateral distractor contact run (max_other_run < 3, matching other_run3 == False).

Strict data isolation:
- Only DEV_TASKS = (0, 1, 2) are permitted; diagnostic (3-6) and reserved holdout (7-9) are rejected.
- Any counterfactual cell whose prompt or target names a sealed holdout object (orange_juice,
  salad_dressing, tomato_sauce) is explicitly rejected (sealed_prompt_strings_present = False).
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import random
import sys
import time

import numpy as np

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
sys.path.insert(0, str(SHARED / 'claude-003'))
sys.path.insert(0, str(SHARED / 'claude-004'))
sys.path.insert(0, str(SHARED / 'codex-003'))
sys.path.insert(0, str(SHARED / 'codex-004'))
sys.path.insert(0, str(SHARED / 'codex-006'))
sys.path.insert(0, str(SHARED / 'codex-002'))

from collect_clean_safe_demos import is_sealed_prompt_or_target, run_recorded_oracle_trimmed  # noqa: E402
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

MODE_CHOICES = ('swap_e1', 'drop_recov')
POOL_FOR_MODE = {
    'swap_e1': 'P_onmanifold_swap_e1',
    'drop_recov': 'P_onmanifold_drop_recov',
}
ACTION_SOURCE_TAG = 'policy_closed_loop_onmanifold'


def compute_action_manifold_stats(action_arrays: list[np.ndarray]) -> dict:
    """Quantify smoothness and box-clipping alignment of recorded action sequences."""
    if not action_arrays:
        return dict(
            num_episodes=0,
            total_frames=0,
            mean_frames=0.0,
            mean_abs_xyz=[0.0, 0.0, 0.0],
            std_xyz=[0.0, 0.0, 0.0],
            p95_abs_xyz=[0.0, 0.0, 0.0],
            box_clip_080_frac=0.0,
            mean_abs_jerk_xyz=0.0,
        )
    all_a = np.concatenate(action_arrays, axis=0).astype(np.float64)
    xyz = all_a[:, :3]
    abs_xyz = np.abs(xyz)
    max_abs_xyz = abs_xyz.max(axis=1)
    # codex-004 scripted oracle clips delta xyz hard to [-0.80, 0.80]
    box_clip_mask = (max_abs_xyz >= 0.795) & (max_abs_xyz <= 0.805)
    jerks = [float(np.abs(np.diff(a[:, :3], axis=0)).mean()) for a in action_arrays if a.shape[0] > 1]
    return dict(
        num_episodes=len(action_arrays),
        total_frames=int(all_a.shape[0]),
        mean_frames=round(float(np.mean([a.shape[0] for a in action_arrays])), 2),
        mean_abs_xyz=[round(float(v), 4) for v in abs_xyz.mean(axis=0)],
        std_xyz=[round(float(v), 4) for v in xyz.std(axis=0)],
        p95_abs_xyz=[round(float(v), 4) for v in np.percentile(abs_xyz, 95, axis=0)],
        box_clip_080_frac=round(float(box_clip_mask.mean()), 4),
        mean_abs_jerk_xyz=round(float(np.mean(jerks)) if jerks else 0.0, 4),
    )


def _sim():
    import audit
    import check_layouts
    import oracle
    from scoring import score_trace
    import verify

    return audit, check_layouts, oracle, score_trace, verify


def run_policy_closed_loop_verified(
    env,
    obs_start: dict,
    row: dict,
    ids,
    policy,
    *,
    seed: int,
    max_steps: int = 230,
    trim_settled_frames: int = 10,
    max_allowed_other_run: int = 2,
) -> dict:
    """Roll out SmolVLA closed-loop from obs_start and accept only strict, zero-collateral completions."""
    import torch
    from libero.libero.benchmark.vla_adapters import make_vla_observation

    audit, _, oracle, score_trace, _ = _sim()
    m, d = env.sim.model._model, env.sim.data._data
    target = row['target']
    a_name, b_name = row['A'], row['B']
    body = ids[int(target == b_name)]
    other = b_name if target == a_name else a_name
    bin_site = m.site('basket_1_contain_region').id
    start_z = float(d.xpos[body, 2])
    contacts = oracle.Fingers(env)

    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    policy.reset()

    imgs1, imgs2, states, actions = [], [], [], []
    traces = []
    held_t = lifted_t = carried_t = None
    other_run = 0
    max_other_run = 0
    still = 0
    obs = obs_start

    for t in range(1, max_steps + 1):
        vla_obs = make_vla_observation(obs, row['instruction'])
        act = np.asarray(policy.predict(vla_obs), dtype=np.float32).copy()
        if act.shape != (7,) or not np.isfinite(act).all() or float(np.abs(act).max()) > 1.0:
            return dict(ok=False, reason='invalid_action')

        i1, i2, st8 = pack_obs(obs)
        imgs1.append(i1)
        imgs2.append(i2)
        states.append(st8)
        actions.append(act)

        obs, _, _, _ = env.step(act.copy())
        env.sim.forward()
        try:
            audit.healthy(env)
        except AssertionError:
            return dict(ok=False, reason='unhealthy')

        mask, stable = contacts.observe()
        if other in mask:
            other_run += 1
            if other_run > max_other_run:
                max_other_run = other_run
        else:
            other_run = 0

        if max_other_run > max_allowed_other_run:
            return dict(ok=False, reason='collateral_contact', max_other_run=max_other_run)

        dz = float(d.xpos[body, 2]) - start_z
        if target in stable:
            held_t = held_t or t
            if dz >= 0.050:
                lifted_t = lifted_t or t
                if np.linalg.norm(d.xpos[body, :2] - d.site_xpos[bin_site, :2]) <= 0.050:
                    carried_t = carried_t or t

        now = (audit.inside(env, target), audit.inside(env, other))
        traces.append(now)
        still = still + 1 if (now[0] and not now[1] and not mask) else 0
        if still >= trim_settled_frames:
            break

    trace = score_trace(traces, len(traces))
    passed = bool(
        trace['complete']
        and trace['window_final'] == 'new_only'
        and held_t is not None
        and lifted_t is not None
        and carried_t is not None
        and still >= trim_settled_frames
        and max_other_run <= max_allowed_other_run
    )
    if not passed:
        return dict(
            ok=False,
            reason='policy_failed',
            settled=still,
            held_t=held_t,
            lifted_t=lifted_t,
            carried_t=carried_t,
            max_other_run=max_other_run,
        )

    return dict(
        ok=True,
        image=np.stack(imgs1, axis=0),
        image2=np.stack(imgs2, axis=0),
        state=np.stack(states, axis=0),
        action=np.stack(actions, axis=0),
        settled_frames=still,
        held_t=int(held_t),
        lifted_t=int(lifted_t),
        carried_t=int(carried_t),
        max_other_run=int(max_other_run),
        strict_verified=True,
    )


def prepare_handoff_state(env, obs_start: dict, row: dict, ids, mode: str) -> dict:
    """Advance simulator to E1 (t=36) or confirmed E4-static post-drop (t=130) without recording oracle frames."""
    audit, _, oracle, _, _ = _sim()
    if mode == 'swap_e1':
        pre = run_recorded_oracle_trimmed(env, obs_start, row, ids, stop_at_t=36, trim_settled_frames=10)
        if 'obs' not in pre:
            return dict(ok=False, reason=pre.get('reason', 'e1_prefix_failed'))
        target, other = row['target'], (row['B'] if row['target'] == row['A'] else row['A'])
        if audit.inside(env, target) or audit.inside(env, other):
            return dict(ok=False, reason='entered_during_e1_prefix')
        return dict(ok=True, obs=pre['obs'], drop_dz_mm=None)

    if mode == 'drop_recov':
        pre = run_recorded_oracle_trimmed(env, obs_start, row, ids, stop_at_t=110, trim_settled_frames=10)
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
        return dict(ok=True, obs=obs, drop_dz_mm=round(1000.0 * drop_dz, 2))

    raise ValueError(f'Unknown mode: {mode}')


def main() -> int:
    parser = argparse.ArgumentParser(description='Collect sharded on-manifold closed-loop SmolVLA rollouts on dev 0-2.')
    parser.add_argument('--mode', required=True, choices=MODE_CHOICES)
    parser.add_argument('--teacher-name', required=True)
    parser.add_argument('--teacher-checkpoint', required=True)
    parser.add_argument('--task-id', type=int, required=True)
    parser.add_argument('--cell', required=True, choices=CELLS_ALL)
    parser.add_argument('--out-dir', required=True)
    parser.add_argument('--shard-meta-out', required=True)
    parser.add_argument('--target-episodes', type=int, default=10)
    parser.add_argument('--max-seeds-per-init', type=int, default=5)
    parser.add_argument('--max-policy-steps', type=int, default=230)
    parser.add_argument('--trim-settled-frames', type=int, default=10)
    parser.add_argument('--horizon', type=int, default=10)
    parser.add_argument('--gpu-id', type=int, default=0)
    args = parser.parse_args()

    t0 = time.perf_counter()
    audit, check_layouts, _, _, verify = _sim()
    table = verify.read(SHARED / 'codex-004/physical_v1.csv')
    all_tasks = sorted({r['source_task'] for r in table})
    assert all_tasks[:3] == list(DEV_TASK_NAMES), all_tasks[:3]

    task_id = int(args.task_id)
    task_name = all_tasks[task_id]
    assert_dev_only(task_id, task_name)

    base_rows = {r['cell']: r for r in table if verify.key(r)[:2] == (task_name, 0)}
    assert set(base_rows) == set(CELLS_ALL)
    assert all(r['split'] == 'dev' for r in base_rows.values())
    row = base_rows[args.cell]
    if is_sealed_prompt_or_target(row['instruction'], row['target']):
        raise ValueError(f'Refusing sealed prompt/target cell: task={task_id} cell={args.cell} row={row}')

    from eval_stage8_smolvla import load_smolvla, sha256_file  # noqa: E402

    ckpt_dir = Path(args.teacher_checkpoint).resolve()
    teacher_sha = sha256_file(ckpt_dir / 'model.safetensors')
    policy = load_smolvla(ckpt_dir, args.horizon)

    source_states, _ = audit.read_source(task_name, base_rows['original_A'])
    n_states = len(source_states)
    layout = args.cell.split('_')[0]
    cell_idx = CELLS_ALL.index(args.cell)
    mode_offset = 0 if args.mode == 'swap_e1' else 500000

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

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

    episodes: list[dict] = []
    action_arrays: list[np.ndarray] = []
    passing_inits: list[int] = []
    attempts_total = 0
    fallback_extra_seeds = 0
    reject_reasons: dict[str, int] = {}

    def _try_collect(init_idx: int, attempt: int, suffix: str) -> bool:
        nonlocal attempts_total
        attempts_total += 1
        src_vec = source_states[init_idx]
        obs0, ids = setup_scene(env, src_vec, row, init_idx, layout)
        if obs0 is None:
            reject_reasons['setup_failed'] = reject_reasons.get('setup_failed', 0) + 1
            return False
        handoff = prepare_handoff_state(env, obs0, row, ids, args.mode)
        if not handoff['ok']:
            r = str(handoff.get('reason', 'handoff_failed'))
            reject_reasons[r] = reject_reasons.get(r, 0) + 1
            return False
        seed = 70500 + mode_offset + task_id * 10000 + cell_idx * 1000 + init_idx * 20 + attempt
        ep = run_policy_closed_loop_verified(
            env,
            handoff['obs'],
            row,
            ids,
            policy,
            seed=seed,
            max_steps=args.max_policy_steps,
            trim_settled_frames=args.trim_settled_frames,
            max_allowed_other_run=2,
        )
        if not ep['ok']:
            r = str(ep.get('reason', 'policy_failed'))
            reject_reasons[r] = reject_reasons.get(r, 0) + 1
            return False

        fname = f't{task_id}_i{init_idx:02d}_{args.cell}_{suffix}.npz'
        np.savez_compressed(
            out_dir / fname,
            image=ep['image'],
            image2=ep['image2'],
            state=ep['state'],
            action=ep['action'],
        )
        action_arrays.append(ep['action'])
        meta = dict(
            file=fname,
            task_id=task_id,
            source_task=task_name,
            init_index=init_idx,
            cell=args.cell,
            target=row['target'],
            task=row['instruction'],
            mode=args.mode,
            teacher_name=args.teacher_name,
            teacher_weights_sha256=teacher_sha,
            action_source=ACTION_SOURCE_TAG,
            rollout_seed=seed,
            seed_attempt=attempt,
            frames=int(ep['action'].shape[0]),
            settled_frames=int(ep['settled_frames']),
            held_t=int(ep['held_t']),
            lifted_t=int(ep['lifted_t']),
            carried_t=int(ep['carried_t']),
            max_other_run=int(ep['max_other_run']),
            strict_verified=True,
        )
        if handoff['drop_dz_mm'] is not None:
            meta['drop_dz_mm'] = handoff['drop_dz_mm']
        episodes.append(meta)
        return True

    try:
        # Pass 1: maximize unique dev init states across all 50 available states
        for init_idx in range(n_states):
            if len(episodes) >= args.target_episodes:
                break
            for attempt in range(args.max_seeds_per_init):
                if _try_collect(init_idx, attempt, f's{attempt}'):
                    passing_inits.append(init_idx)
                    print(
                        f'[{args.mode} t{task_id}:{args.cell}] collected {len(episodes)}/{args.target_episodes} '
                        f'(init={init_idx}, attempt={attempt}, frames={episodes[-1]["frames"]})',
                        flush=True,
                    )
                    break

        # Pass 2: if fewer than target_episodes unique inits passed, sample fresh independent Flow Matching seeds
        # on passing inits to preserve exact cell balance while transparently logging unique_inits.
        if len(episodes) < args.target_episodes and passing_inits:
            extra_round = args.max_seeds_per_init
            while len(episodes) < args.target_episodes and extra_round < args.max_seeds_per_init + 15:
                for init_idx in passing_inits:
                    if len(episodes) >= args.target_episodes:
                        break
                    if _try_collect(init_idx, extra_round, f's{extra_round}'):
                        fallback_extra_seeds += 1
                        print(
                            f'[{args.mode} t{task_id}:{args.cell}] fallback collected {len(episodes)}/{args.target_episodes} '
                            f'(init={init_idx}, attempt={extra_round}, frames={episodes[-1]["frames"]})',
                            flush=True,
                        )
                extra_round += 1
    finally:
        env.close()

    if len(episodes) != args.target_episodes:
        raise RuntimeError(
            f'Shard {args.mode} t{task_id}:{args.cell} collected only {len(episodes)}/{args.target_episodes} '
            f'after {attempts_total} attempts; rejects={reject_reasons}'
        )

    shard_doc = dict(
        schema='stage8-onmanifold-shard-v1',
        pool=POOL_FOR_MODE[args.mode],
        mode=args.mode,
        teacher_name=args.teacher_name,
        teacher_weights_sha256=teacher_sha,
        action_source=ACTION_SOURCE_TAG,
        task_id=task_id,
        source_task=task_name,
        cell=args.cell,
        sealed_holdout_touched=False,
        diagnostic_tasks_touched=False,
        sealed_prompt_strings_present=False,
        target_episodes=args.target_episodes,
        collected_episodes=len(episodes),
        unique_inits=len({e['init_index'] for e in episodes}),
        fallback_extra_seeds=fallback_extra_seeds,
        attempts_total=attempts_total,
        pass_rate=round(len(episodes) / max(1, attempts_total), 4),
        reject_reasons=reject_reasons,
        manifold_stats=compute_action_manifold_stats(action_arrays),
        elapsed_s=round(time.perf_counter() - t0, 2),
        episodes=episodes,
    )
    meta_path = Path(args.shard_meta_out).resolve()
    meta_path.parent.mkdir(parents=True, exist_ok=True)
    meta_path.write_text(json.dumps(shard_doc, indent=2) + '\n', encoding='utf-8')
    print(
        f'[DONE {args.mode} t{task_id}:{args.cell}] n={len(episodes)} unique_inits={shard_doc["unique_inits"]} '
        f'attempts={attempts_total} mlen={shard_doc["manifold_stats"]["mean_frames"]} '
        f'p95={shard_doc["manifold_stats"]["p95_abs_xyz"]}',
        flush=True,
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
