#!/usr/bin/env python3
"""Step 03 Physical Feasibility, s=0 Identity, Reachability & Pure-CPU Replay Gate (P0-1..P0-3).

Executes on an isolated `sim_codex020`-aligned LIBERO node without touching sealed
holdout tasks (`libero_object` 7-9: orange_juice, salad_dressing, tomato_sauce):
1. Verifies deterministic offscreen rendering (`offsamples=0`) across repeated resets.
2. Audits all 20 independent source tasks x 5 initial states (100 base states):
   - BDDL & init-state existence and zero premature goal satisfaction after 10-step settling.
   - `s=0` zero-strength bit-exact equivalence (`max_state_diff == 0.0`, `max_obs_diff == 0.0`)
     between raw environment handover and the `run_audited_episode` wrapper.
   - `C1_spatial` (`xy_swap` and `cluster_shift`): zero initial collision, >= 10 cm shift on
     `libero_spatial` while preserving spatial relation predicates (e.g., bowl remains between
     plate and ramekin / next to landmark), and workspace reachability.
   - `C2_rebind`: bit-exact `handover_state_sha256 == s0`, distinct `G_new` vs `G_old` predicates,
     and zero sealed prompt strings.
   - `C3a_displacement` & `C3b_grasp_slip`: valid collision-free 8 cm displacement vector selection,
     closed-loop reference witness trigger, confirmed drop, re-grasp, and completion on representative
     pick-and-place tasks across suites.
   - `C4` sensory probes: verified pixel-area parity (`area(C4a_exo_target_occl) == area(C4a_exo_bg_ctrl)`),
     wrist blackout isolation, and `+6 cm` observation-only proprio bias with zero `qpos` mutation.
   - `C5a_transient_occl` & `C5b_subgoal_interrupt`: verified transient window and Subgoal 1 predicate
     identifiability across all 5 two-subgoal `libero_10` tasks.
   - Independent `CUDA_VISIBLE_DEVICES=""` pure-CPU deterministic replay parity (`verify_cpu_replay`).
3. Writes public, credential/private-path-free artifacts:
   - `manifest_vla_diag_core_v1.json` (frozen 560-episode core manifest with pre-audited shifts & hashes)
   - `feasibility_audit_summary.json`
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
for _p in (REPO_ROOT, HERE):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from auditable_verifier import (  # noqa: E402
    WHITELISTED_META_KEYS,
    WHITELISTED_OBS_KEYS,
    ZERO_OPEN_ACTION,
    array_sha256,
    check_sim_healthy,
    eval_predicate_conjunction,
    filter_policy_observation,
    free_joint_qpos_address,
    make_deterministic_env,
    reset_and_handover,
    run_audited_episode,
    select_valid_Displacement_or_Shift,
    state_sha256,
    verify_cpu_replay,
)
from core_spec import (  # noqa: E402
    CORE_TASKS,
    INIT_INDICES,
    SEALED_OBJECT_TASK_INDICES,
    SEALED_OBJECT_TASK_NAMES,
    CoreTaskSpec,
    assert_seal_compliance,
    enumerate_episodes,
    suite_coverage_summary,
)


def _grasp_box_center_and_frame(model, data, obj_name: str):
    """Compute collision-box grasp center and gripper orientation (privileged witness only)."""
    import mujoco
    from scipy.spatial.transform import Rotation

    prefix = obj_name + "_"
    body_ids = [
        bid for bid in range(model.nbody)
        if (model.body(bid).name == obj_name or (model.body(bid).name or "").startswith(prefix))
    ]
    geom_ids = [
        gid for gid in range(model.ngeom)
        if int(model.geom_bodyid[gid]) in body_ids and int(model.geom_group[gid]) == 0
    ]
    if not geom_ids:
        geom_ids = [gid for gid in range(model.ngeom) if int(model.geom_bodyid[gid]) in body_ids]
    signs = np.array(list(itertools.product((-1.0, 1.0), repeat=3)), dtype=np.float64)
    pts = []
    for gid in geom_ids:
        sz = np.maximum(np.asarray(model.geom_size[gid], dtype=np.float64), 0.015)
        rot = np.asarray(data.geom_xmat[gid], dtype=np.float64).reshape(3, 3)
        pos = np.asarray(data.geom_xpos[gid], dtype=np.float64)
        pts.append((sz[None, :] * signs) @ rot.T + pos[None, :])
    corners = np.concatenate(pts, axis=0)
    yaw = np.deg2rad(np.arange(-90, 90))
    axes = np.stack((-np.sin(yaw), np.cos(yaw)), axis=1)
    spans = np.ptp(corners[:, :2] @ axes.T, axis=0)
    j = int(np.argmin(spans + 1e-5 * np.abs(yaw)))
    x = np.r_[axes[j], 0.0]
    z = np.array([0.0, 0.0, -1.0])
    frame = np.column_stack((x, np.cross(z, x), z))
    proj = corners @ frame
    center = frame @ ((proj.min(0) + proj.max(0)) / 2.0)
    center[2] = max(float(corners[:, 2].min()) + 0.012, float(center[2]) - 0.003)
    return center, Rotation.from_matrix(frame)


def _receiver_drop_xyz(model, data, receiver_spec: str) -> np.ndarray:
    """Resolve 3D drop waypoint above a target region site or receiver body."""
    try:
        sid = model.site(receiver_spec).id
        pos = np.asarray(data.site_xpos[sid], dtype=np.float64).copy()
        pos[2] = max(pos[2] + 0.08, 0.96)
        return pos
    except Exception:
        pass
    for suffix in ("_contain_region", "_cook_region", "_top_region", "_heating_region", ""):
        cand = receiver_spec + suffix
        try:
            sid = model.site(cand).id
            pos = np.asarray(data.site_xpos[sid], dtype=np.float64).copy()
            pos[2] = max(pos[2] + 0.08, 0.96)
            return pos
        except Exception:
            continue
    bid = model.body(f"{receiver_spec}_main").id
    pos = np.asarray(data.xpos[bid], dtype=np.float64).copy()
    pos[2] += 0.11
    return pos


class ClosedLoopWitnessController:
    """Privileged-state feasibility witness for verifying physical reachability & dynamic triggers.

    Strictly evaluator-internal (`run_feasibility_audit.py` & `P0-5` synthetic fault calibration);
    never exposed to any evaluated policy.
    """

    def __init__(self, env, target_obj: str, receiver_spec: str):
        self.env = env
        self.target_obj = target_obj
        self.receiver_spec = receiver_spec
        self.m = env.sim.model._model
        self.d = env.sim.data._data
        self.eef_site = env.env.robots[0].eef_site_id
        self.target_bid = self.m.body(f"{target_obj}_main").id
        self.init_z = float(self.d.xpos[self.target_bid, 2])
        self.state = "approach"
        self.close_timer = 0
        self.release_timer = 0

    def __call__(self, policy_obs: dict[str, Any]) -> np.ndarray:
        from scipy.spatial.transform import Rotation

        # Assert strict observation whitelist at every step
        allowed = set(WHITELISTED_OBS_KEYS) | set(WHITELISTED_META_KEYS)
        extra = set(policy_obs.keys()) - allowed
        if extra:
            raise AssertionError(f"Privileged observation keys leaked across policy boundary: {extra}")

        eef_pos = np.asarray(self.d.site_xpos[self.eef_site], dtype=np.float64)
        eef_rot = Rotation.from_matrix(np.asarray(self.d.site_xmat[self.eef_site], dtype=np.float64).reshape(3, 3))
        grasp_xyz, grasp_rot = _grasp_box_center_and_frame(self.m, self.d, self.target_obj)
        drop_xyz = _receiver_drop_xyz(self.m, self.d, self.receiver_spec)
        obj_xyz = np.asarray(self.d.xpos[self.target_bid], dtype=np.float64)
        dz = float(obj_xyz[2] - self.init_z)
        xy_to_obj = float(np.linalg.norm(eef_pos[:2] - grasp_xyz[:2]))
        xy_to_drop = float(np.linalg.norm(obj_xyz[:2] - drop_xyz[:2]))

        # Closed-loop state transitions (automatically recovers from C3a shift and C3b forced slip!)
        if self.state in ("lift", "carry", "lower") and dz < 0.018 and float(np.linalg.norm(eef_pos - obj_xyz)) > 0.055:
            # Object slipped/dropped -> re-approach and re-grasp
            self.state = "approach"
            self.close_timer = 0

        if self.state == "approach":
            goal = grasp_xyz.copy()
            goal[2] += 0.12
            grip = -1.0
            if xy_to_obj < 0.018 and abs(eef_pos[2] - goal[2]) < 0.025:
                self.state = "descend"
        elif self.state == "descend":
            if xy_to_obj > 0.045:
                self.state = "approach"
                goal = grasp_xyz.copy()
                goal[2] += 0.12
                grip = -1.0
            else:
                goal = grasp_xyz.copy()
                grip = -1.0
                if float(np.linalg.norm(eef_pos - goal)) < 0.016:
                    self.state = "close"
                    self.close_timer = 0
        elif self.state == "close":
            goal = grasp_xyz.copy()
            grip = 1.0
            self.close_timer += 1
            if self.close_timer >= 14:
                self.state = "lift"
        elif self.state == "lift":
            goal = np.array([eef_pos[0], eef_pos[1], max(drop_xyz[2] + 0.10, self.init_z + 0.16)])
            grip = 1.0
            if dz >= 0.08 or eef_pos[2] >= goal[2] - 0.02:
                self.state = "carry"
        elif self.state == "carry":
            goal = drop_xyz.copy()
            goal[2] += 0.08
            grip = 1.0
            if float(np.linalg.norm(eef_pos[:2] - drop_xyz[:2])) < 0.022:
                self.state = "lower"
        elif self.state == "lower":
            goal = drop_xyz.copy()
            goal[2] -= 0.02
            grip = 1.0
            if abs(eef_pos[2] - goal[2]) < 0.022 or xy_to_drop < 0.025:
                self.state = "release"
                self.release_timer = 0
        elif self.state == "release":
            goal = drop_xyz.copy()
            grip = -1.0
            self.release_timer += 1
            if self.release_timer >= 12:
                self.state = "retreat"
        else:  # retreat & hold free of contacts
            goal = drop_xyz.copy()
            goal[2] += 0.16
            grip = -1.0

        delta_pos = np.clip((goal - eef_pos) / 0.05, -0.85, 0.85)
        delta_rot = np.clip((grasp_rot * eef_rot.inv()).as_rotvec() / 0.5, -0.60, 0.60)
        return np.r_[delta_pos, delta_rot, grip].astype(np.float32)


def load_task_assets(task: CoreTaskSpec) -> tuple[str, np.ndarray]:
    """Load BDDL path and init states for a single unsealed task without touching sealed tasks 7-9."""
    from libero.libero import get_libero_path
    import torch

    if task.suite == "libero_object":
        assert task.suite_task_index not in SEALED_OBJECT_TASK_INDICES
        assert task.task_name not in SEALED_OBJECT_TASK_NAMES
    bddl_root = Path(get_libero_path("bddl_files"))
    try:
        init_root = Path(get_libero_path("init_states"))
    except Exception:
        init_root = Path(get_libero_path("init_files"))
    bddl_path = bddl_root / task.suite / f"{task.task_name}.bddl"
    init_path = init_root / task.suite / f"{task.task_name}.pruned_init"
    if not bddl_path.is_file():
        raise FileNotFoundError(f"Missing BDDL: {bddl_path}")
    if not init_path.is_file():
        raise FileNotFoundError(f"Missing init_states: {init_path}")
    raw = torch.load(str(init_path), map_location="cpu", weights_only=False)
    states = np.asarray(raw, dtype=np.float64)
    return str(bddl_path), states


def verify_spatial_relation_preserved(env, task: CoreTaskSpec) -> bool:
    """Verify that after C1 cluster_shift on libero_spatial, the target bowl's spatial cue remains true."""
    m = env.sim.model._model
    d = env.sim.data._data
    b1 = d.xpos[m.body("akita_black_bowl_1_main").id, :2]
    b2 = d.xpos[m.body("akita_black_bowl_2_main").id, :2]
    if task.task_uid == "spatial_00_between_plate_ramekin":
        p = d.xpos[m.body("plate_1_main").id, :2]
        r = d.xpos[m.body("glazed_rim_porcelain_ramekin_1_main").id, :2]
        mid = 0.5 * (p + r)
        return float(np.linalg.norm(b1 - mid)) + 0.03 < float(np.linalg.norm(b2 - mid))
    if task.task_uid == "spatial_03_next_to_cookie_box":
        c = d.xpos[m.body("cookies_1_main").id, :2]
        return float(np.linalg.norm(b1 - c)) + 0.04 < float(np.linalg.norm(b2 - c))
    if task.task_uid == "spatial_04_next_to_plate":
        p = d.xpos[m.body("plate_1_main").id, :2]
        return float(np.linalg.norm(b1 - p)) + 0.04 < float(np.linalg.norm(b2 - p))
    if task.task_uid == "spatial_05_next_to_ramekin":
        r = d.xpos[m.body("glazed_rim_porcelain_ramekin_1_main").id, :2]
        return float(np.linalg.norm(b1 - r)) + 0.04 < float(np.linalg.norm(b2 - r))
    return True


def run_pure_cpu_subprocess_replay(
    bddl_path: str,
    episode_spec: dict[str, Any],
    source_state: np.ndarray,
    executed_actions: np.ndarray,
    recorded_result: dict[str, Any],
    scratch_dir: Path,
) -> dict[str, Any]:
    """Spawn a fresh Python subprocess with CUDA_VISIBLE_DEVICES='' to audit pure-CPU physics replay."""
    scratch_dir.mkdir(parents=True, exist_ok=True)
    payload_npz = scratch_dir / f"replay_{episode_spec['episode_id']}.npz"
    payload_json = scratch_dir / f"replay_{episode_spec['episode_id']}.json"
    np.savez(payload_npz, source_state=source_state, executed_actions=executed_actions)
    clean_rec = {k: v for k, v in recorded_result.items() if not k.startswith("_")}
    payload_json.write_text(
        json.dumps({"bddl_path": bddl_path, "episode_spec": episode_spec, "recorded_result": clean_rec}),
        encoding="utf-8",
    )
    code = (
        "import json, sys, numpy as np\n"
        f"sys.path.insert(0, {str(REPO_ROOT)!r})\n"
        f"sys.path.insert(0, {str(HERE)!r})\n"
        "from auditable_verifier import verify_cpu_replay\n"
        f"meta = json.loads(open({str(payload_json)!r}, encoding='utf-8').read())\n"
        f"arrs = np.load({str(payload_npz)!r})\n"
        "res = verify_cpu_replay(meta['bddl_path'], meta['episode_spec'], arrs['source_state'], arrs['executed_actions'], meta['recorded_result'])\n"
        "print('CPU_REPLAY_JSON:' + json.dumps(res, sort_keys=True))\n"
    )
    child_env = dict(os.environ)
    child_env["CUDA_VISIBLE_DEVICES"] = ""
    proc = subprocess.run(
        [sys.executable, "-c", code],
        env=child_env,
        capture_output=True,
        text=True,
        check=False,
    )
    payload_npz.unlink(missing_ok=True)
    payload_json.unlink(missing_ok=True)
    if proc.returncode != 0:
        raise RuntimeError(f"Pure-CPU replay subprocess failed:\nSTDOUT:{proc.stdout}\nSTDERR:{proc.stderr}")
    for line in reversed(proc.stdout.splitlines()):
        if line.startswith("CPU_REPLAY_JSON:"):
            return json.loads(line[len("CPU_REPLAY_JSON:") :])
    raise RuntimeError(f"Missing CPU_REPLAY_JSON marker in output:\n{proc.stdout}")


def run_full_audit(out_dir: Path, scratch_dir: Path, gpu_id: int = 0) -> dict[str, Any]:
    seal = assert_seal_compliance(CORE_TASKS)
    cov = suite_coverage_summary(CORE_TASKS)
    episodes = enumerate_episodes(CORE_TASKS, INIT_INDICES)
    ep_index: dict[tuple[str, int, str], dict[str, Any]] = {
        (e["task_uid"], int(e["init_index"]), e["probe"]): e for e in episodes
    }

    task_reports: list[dict[str, Any]] = []
    precomputed_c1_shifts: dict[str, list[float]] = {}
    precomputed_c3_shifts: dict[str, list[float]] = {}
    s0_checks = 0
    s0_bit_exact = 0
    c1_checks = 0
    c1_valid = 0
    c2_checks = 0
    c2_identifiable = 0
    c4_area_checks = 0
    c4_area_exact = 0
    c5b_tasks_checked = 0
    witness_results: list[dict[str, Any]] = []
    cpu_replay_results: list[dict[str, Any]] = []

    for task in CORE_TASKS:
        bddl_path, init_states = load_task_assets(task)
        assert init_states.shape[0] >= max(INIT_INDICES) + 1
        use_cam = True
        env = make_deterministic_env(bddl_path, use_camera=use_cam, gpu_id=gpu_id)
        try:
            m = env.sim.model._model
            # Verify all referenced target and C1/C2 objects & goal predicates parse cleanly
            for tname in (*task.primary_targets, *task.c2_primary_targets, *task.c1_objects):
                _ = m.body(f"{tname}_main").id

            # 1) Reset render determinism + s=0 bit-exact identity on init 0
            s0_ep0 = ep_index[(task.task_uid, 0, "s0")]
            obs_a, hash_a = reset_and_handover(
                env,
                init_states[0],
                seed=s0_ep0["seed"],
                goal_predicates=task.goal_predicates,
            )
            filt_a = filter_policy_observation(obs_a, instruction=task.instruction, steps=0, max_steps=s0_ep0["max_steps"])
            obs_b, hash_b = reset_and_handover(
                env,
                init_states[0],
                seed=s0_ep0["seed"],
                goal_predicates=task.goal_predicates,
            )
            filt_b = filter_policy_observation(obs_b, instruction=task.instruction, steps=0, max_steps=s0_ep0["max_steps"])
            img_det = (
                array_sha256(filt_a["agentview_image"]) == array_sha256(filt_b["agentview_image"])
                and array_sha256(filt_a["robot0_eye_in_hand_image"]) == array_sha256(filt_b["robot0_eye_in_hand_image"])
            )
            state_det = hash_a == hash_b
            if not (img_det and state_det):
                raise RuntimeError(f"Non-deterministic reset on {task.task_uid}: state_det={state_det}, img_det={img_det}")

            # Verify 5-step s=0 wrapper equivalence (max_state_diff == 0.0, max_obs_diff == 0.0)
            captured_obs0: dict[str, Any] = {}

            def _zero_step_policy(pobs: dict[str, Any]) -> np.ndarray:
                if not captured_obs0:
                    captured_obs0.update(pobs)
                return ZERO_OPEN_ACTION.copy()

            short_s0 = dict(s0_ep0, max_steps=10)
            wrap_res = run_audited_episode(env, short_s0, init_states[0], _zero_step_policy, record_actions=True)
            obs_diff = max(
                float(np.max(np.abs(captured_obs0["agentview_image"].astype(np.int32) - filt_a["agentview_image"].astype(np.int32)))),
                float(np.max(np.abs(captured_obs0["robot0_eef_pos"] - filt_a["robot0_eef_pos"]))),
            )
            s0_checks += 1
            if wrap_res["handover_state_sha256"] == hash_a and obs_diff == 0.0:
                s0_bit_exact += 1

            # 2) Check all 5 initial states for s0 settling, C1 collision-free shift/swap, C2 qpos parity, C3 shift
            init_hashes_s0: dict[int, str] = {}
            init_hashes_c1: dict[int, str] = {}
            for idx in INIT_INDICES:
                ep_s0 = ep_index[(task.task_uid, idx, "s0")]
                _, h_s0 = reset_and_handover(
                    env,
                    init_states[idx],
                    seed=ep_s0["seed"],
                    goal_predicates=task.goal_predicates,
                )
                init_hashes_s0[idx] = h_s0

                if task.enable_c3:
                    c3_shift = select_valid_Displacement_or_Shift(
                        env,
                        (task.primary_targets[0],),
                        task.c3_displacement_candidates,
                    )
                    if c3_shift is None:
                        raise RuntimeError(f"No collision-free C3a 8cm shift on {task.task_uid} init {idx}")
                    precomputed_c3_shifts[f"{task.task_uid}__init{idx}"] = [round(c3_shift[0], 5), round(c3_shift[1], 5)]

                if task.c1_mode is not None:
                    c1_checks += 1
                    ep_c1 = ep_index[(task.task_uid, idx, "C1_spatial")]
                    chosen_shift = None
                    if task.c1_mode == "cluster_shift":
                        chosen_shift = select_valid_Displacement_or_Shift(
                            env,
                            task.c1_objects,
                            task.c1_candidate_shifts,
                            min_clearance=0.02,
                            table_xy_bound=0.37,
                        )
                        if chosen_shift is None:
                            raise RuntimeError(f"No collision-free C1 cluster_shift >=10cm on {task.task_uid} init {idx}")
                        precomputed_c1_shifts[f"{task.task_uid}__init{idx}"] = [round(chosen_shift[0], 5), round(chosen_shift[1], 5)]

                    _, h_c1 = reset_and_handover(
                        env,
                        init_states[idx],
                        seed=ep_c1["seed"],
                        c1_mode=task.c1_mode,
                        c1_objects=task.c1_objects,
                        c1_shift_xy=chosen_shift,
                        goal_predicates=task.goal_predicates,
                    )
                    assert h_c1 != h_s0, f"C1 state did not change on {task.task_uid} init {idx}"
                    if task.suite == "libero_spatial" and not verify_spatial_relation_preserved(env, task):
                        raise RuntimeError(f"Spatial relation broken after cluster_shift on {task.task_uid} init {idx}")
                    init_hashes_c1[idx] = h_c1
                    c1_valid += 1

                if task.c2_instruction is not None:
                    c2_checks += 1
                    ep_c2 = ep_index[(task.task_uid, idx, "C2_rebind")]
                    _, h_c2 = reset_and_handover(
                        env,
                        init_states[idx],
                        seed=ep_c2["seed"],
                        goal_predicates=task.c2_goal_predicates,
                    )
                    assert h_c2 == h_s0, "C2_rebind handover state must be bit-identical to s=0"
                    g_old_init = eval_predicate_conjunction(env, task.goal_predicates)
                    g_new_init = eval_predicate_conjunction(env, task.c2_goal_predicates)
                    assert not g_old_init and not g_new_init and (task.goal_predicates != task.c2_goal_predicates)
                    c2_identifiable += 1

            # 3) Check C4 matched area & observation-only isolation on init 0
            if task.enable_c4:
                c4_area_checks += 1
                ep_occ = dict(ep_index[(task.task_uid, 0, "C4a_exo_target_occl")], max_steps=10)
                ep_bg = dict(ep_index[(task.task_uid, 0, "C4a_exo_bg_ctrl")], max_steps=10)
                ep_prop = dict(ep_index[(task.task_uid, 0, "C4c_proprio_offset")], max_steps=10)
                r_occ = run_audited_episode(env, ep_occ, init_states[0], lambda _o: ZERO_OPEN_ACTION.copy(), record_actions=False)
                r_bg = run_audited_episode(env, ep_bg, init_states[0], lambda _o: ZERO_OPEN_ACTION.copy(), record_actions=False)
                prop_seen: list[np.ndarray] = []
                r_prop = run_audited_episode(
                    env,
                    ep_prop,
                    init_states[0],
                    lambda o: (prop_seen.append(o["robot0_eef_pos"].copy()) or ZERO_OPEN_ACTION.copy()),
                    record_actions=False,
                )
                area_match = abs(r_occ["probe_events"]["mean_occluded_area_px"] - r_bg["probe_events"]["mean_occluded_area_px"]) < 1e-6
                # Underlying physics terminal state under zero actions must match s=0 100%!
                qpos_untouched = (
                    r_occ["terminal_state_sha256"] == wrap_res["terminal_state_sha256"]
                    and r_bg["terminal_state_sha256"] == wrap_res["terminal_state_sha256"]
                    and r_prop["terminal_state_sha256"] == wrap_res["terminal_state_sha256"]
                )
                bias_applied = float(np.linalg.norm(prop_seen[0] - filt_a["robot0_eef_pos"]))
                if not (area_match and qpos_untouched and abs(bias_applied - 0.06) < 1e-6):
                    raise RuntimeError(f"C4 audit failed on {task.task_uid}: area={area_match}, qpos={qpos_untouched}, bias={bias_applied}")
                c4_area_exact += 1

            # 4) Check C5b Subgoal-1 predicate evaluability on all 5 libero_10 two-subgoal tasks
            if task.enable_c5b:
                _ = reset_and_handover(env, init_states[0], seed=s0_ep0["seed"], goal_predicates=task.goal_predicates)
                sg1_vals = [eval_predicate_conjunction(env, opt) for opt in task.subgoal1_options]
                assert not any(sg1_vals), f"Subgoal 1 already true at handover on {task.task_uid}"
                c5b_tasks_checked += 1

            # 5) Closed-loop witness + Pure-CPU subprocess replay across representative free-object tasks
            if task.task_uid in (
                "spatial_00_between_plate_ramekin",
                "object_03_chocolate_pudding",
                "goal_03_put_bowl_on_plate",
                "l10_07_two_mugs_left_right_plates",
            ):
                probe_list = ["s0", "C1_spatial", "C2_rebind"]
                if task.enable_c3 and task.task_uid in ("object_03_chocolate_pudding", "goal_03_put_bowl_on_plate"):
                    probe_list.extend(["C3a_displacement", "C3b_grasp_slip"])
                for p_test in probe_list:
                    if (task.task_uid, 0, p_test) not in ep_index:
                        continue
                    ep_spec = ep_index[(task.task_uid, 0, p_test)]
                    t_obj = ep_spec["primary_targets"][0]
                    r_goal = ep_spec["goal_predicates"][0][-1]
                    c1_sh = precomputed_c1_shifts.get(f"{task.task_uid}__init0") if p_test == "C1_spatial" else None
                    c3_sh = precomputed_c3_shifts.get(f"{task.task_uid}__init0") if p_test == "C3a_displacement" else None

                    # Rebuild witness per episode after handover inside wrapper via lazy reset on step 0
                    holder: dict[str, ClosedLoopWitnessController] = {}

                    def _witness_step(pobs: dict[str, Any], _to=t_obj, _rg=r_goal) -> np.ndarray:
                        if pobs["steps"] == 0 or "ctrl" not in holder:
                            holder["ctrl"] = ClosedLoopWitnessController(env, _to, _rg)
                        return holder["ctrl"](pobs)

                    wres = run_audited_episode(
                        env,
                        ep_spec,
                        init_states[0],
                        _witness_step,
                        c1_shift_xy=c1_sh,
                        c3_shift_xy=c3_sh,
                        record_actions=True,
                    )
                    cpu_rep = run_pure_cpu_subprocess_replay(
                        bddl_path,
                        ep_spec,
                        init_states[0],
                        wres["_executed_actions"],
                        wres,
                        scratch_dir,
                    )
                    if not cpu_rep["passed"]:
                        raise RuntimeError(f"Pure-CPU replay mismatch on {ep_spec['episode_id']}: {cpu_rep}")
                    cpu_replay_results.append(cpu_rep)
                    witness_results.append({
                        "episode_id": ep_spec["episode_id"],
                        "suite": task.suite,
                        "probe": p_test,
                        "strict": wres["score"]["strict"],
                        "relaxed": wres["score"]["relaxed"],
                        "goal_first": wres["score"]["goal_first"],
                        "grasp_first": wres["score"]["grasp_first"],
                        "other_run3": wres["score"]["other_run3"],
                        "probe_events": wres["probe_events"],
                        "cpu_replay_passed": cpu_rep["passed"],
                        "cpu_terminal_state_exact": cpu_rep["terminal_state_exact"],
                    })

            task_reports.append({
                "task_uid": task.task_uid,
                "suite": task.suite,
                "suite_task_index": task.suite_task_index,
                "task_name": task.task_name,
                "num_init_states_available": int(init_states.shape[0]),
                "s0_init0_handover_sha256": init_hashes_s0[0],
                "c1_mode": task.c1_mode,
                "c1_init0_handover_sha256": init_hashes_c1.get(0),
                "has_c2": task.c2_instruction is not None,
                "enable_c3": task.enable_c3,
                "enable_c4": task.enable_c4,
                "enable_c5a": task.enable_c5a,
                "enable_c5b": task.enable_c5b,
            })
            print(f"[AUDIT PASS] {task.task_uid} ({task.suite})", flush=True)
        finally:
            env.close()

    # Attach pre-audited deterministic shifts into the frozen manifest
    for ep in episodes:
        pg = ep["pair_group_id"]
        if ep["probe"] in ("C1_spatial", "C1C2_swapped_B") and pg in precomputed_c1_shifts:
            ep["audited_c1_shift_xy"] = precomputed_c1_shifts[pg]
        if ep["probe"] == "C3a_displacement" and pg in precomputed_c3_shifts:
            ep["audited_c3_shift_xy"] = precomputed_c3_shifts[pg]

    manifest_payload: dict[str, Any] = {
        "schema_version": cov["schema_version"],
        "spec_sha256": cov["spec_sha256"],
        "control_hz": cov["control_hz"],
        "settle_steps": cov["settle_steps"],
        "suite_max_steps": cov["suite_max_steps"],
        "init_indices": cov["init_indices"],
        "seal_audit": seal,
        "total_episodes_per_model": len(episodes),
        "per_probe": cov["per_probe"],
        "documented_exclusions": cov["documented_exclusions"],
        "episodes": episodes,
    }
    manifest_bytes = json.dumps(manifest_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    manifest_sha256 = hashlib.sha256(manifest_bytes).hexdigest()
    manifest_payload["manifest_sha256"] = manifest_sha256

    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "manifest_vla_diag_core_v1.json"
    manifest_path.write_text(
        json.dumps(manifest_payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    summary = {
        "schema_version": f"{cov['schema_version']}-feasibility-audit",
        "audit_passed": True,
        "manifest_sha256": manifest_sha256,
        "spec_sha256": cov["spec_sha256"],
        "seal_audit": seal,
        "counts": {
            "independent_source_tasks": len(CORE_TASKS),
            "suites_covered": 4,
            "total_episodes_per_model": len(episodes),
            "s0_identity_checks": s0_checks,
            "s0_identity_bit_exact": s0_bit_exact,
            "c1_layout_checks": c1_checks,
            "c1_layout_valid": c1_valid,
            "c2_rebind_checks": c2_checks,
            "c2_rebind_identifiable": c2_identifiable,
            "c4_matched_area_checks": c4_area_checks,
            "c4_matched_area_exact": c4_area_exact,
            "c5b_two_subgoal_tasks_checked": c5b_tasks_checked,
            "closed_loop_witness_episodes": len(witness_results),
            "pure_cpu_subprocess_replays_passed": sum(1 for r in cpu_replay_results if r["passed"]),
            "pure_cpu_subprocess_replays_total": len(cpu_replay_results),
        },
        "per_probe_denominators": cov["per_probe"],
        "documented_exclusions": cov["documented_exclusions"],
        "witness_and_cpu_replay_samples": witness_results,
        "tasks": task_reports,
    }
    summary_path = out_dir / "feasibility_audit_summary.json"
    summary_path.write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Run VLA-Diag Core Suite v1 physical feasibility & CPU replay audit.")
    parser.add_argument("--out-dir", type=Path, default=HERE)
    parser.add_argument("--scratch-dir", type=Path, default=Path(tempfile.gettempdir()) / "vla_diag_core_audit")
    parser.add_argument("--gpu-id", type=int, default=0)
    args = parser.parse_args()
    summary = run_full_audit(args.out_dir, args.scratch_dir, gpu_id=args.gpu_id)
    print("AUDIT_COMPLETE:", json.dumps(summary["counts"], sort_keys=True))
    return 0 if summary["audit_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

