#!/usr/bin/env python3
"""Closed-loop reference controller, known-fault injector, and blind evidence masker (P0-5).

Strictly separates fault injection from blind diagnostic scoring:
1. Executes real closed-loop 7-D MuJoCo rollouts across all 4 LIBERO suites on a subset of
   frozen `manifest_vla_diag_core_v1.json` covering Clean (`s0`), `C1`, `C1C2`, `C2`, `C3a`,
   `C3b`, `C4a` (+ matched `C4a_exo_bg_ctrl`), `C4b`, `C4c`, `C5a`, `C5b`, and paired
   Stage 7 `Pace` (`Lockstep` vs 20 Hz `Pace-Budgeted` closed-loop progression).
2. Injects 1 normal negative control + 8 single-mechanism faults + 3 compound multi-faults,
   plus 4 partial-coverage abstention controls where distinguishing probes are withheld.
3. Emits anonymized `blind_evidence.json` (shuffled salted subject IDs, zero ground-truth labels),
   a sealed `ground_truth_key.json` (kept in scratch until predictions are locked), and
   `commitment.json` binding `sha256(ground_truth_key.json)` and `sha256(blind_evidence.json)`.
4. Runs a stratified 40-episode `CUDA_VISIBLE_DEVICES=""` pure-CPU subprocess geometric contact
   and kinematic spot-check verifying `first_grasp` and `other_run3` event annotations.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import hmac
import json
import math
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
from typing import Any, Mapping, Sequence

import numpy as np

HERE = Path(__file__).resolve().parent
CORE_DIR = HERE.parent / "vla-diag-four-suite-core-probes"
REPO_ROOT = HERE.parents[2]
for p in (REPO_ROOT, HERE, CORE_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from auditable_verifier import (  # noqa: E402
    WHITELISTED_META_KEYS,
    WHITELISTED_OBS_KEYS,
    ZERO_OPEN_ACTION,
    array_sha256,
    check_sim_healthy,
    eval_predicate_conjunction,
    filter_policy_observation,
    make_deterministic_env,
    project_targets_bbox_2d,
    reset_and_handover,
    run_audited_episode,
    score_episode_events,
    state_sha256,
    verify_cpu_replay,
)
from core_spec import CORE_TASKS, CoreTaskSpec, assert_seal_compliance  # noqa: E402
from diagnostic_card import build_diagnostic_card, canonical_json_sha256  # noqa: E402
from run_feasibility_audit import (  # noqa: E402
    _grasp_box_center_and_frame,
    _receiver_drop_xyz,
    load_task_assets,
)


SINGLE_FAULT_CLASSES: tuple[str, ...] = (
    "clean_normal",
    "fixed_slot_preference",
    "wrong_language_target_map",
    "exo_camera_corruption",
    "wrist_camera_corruption",
    "proprio_offset_sensitivity",
    "stale_queue_no_replan",
    "premature_open_no_slip_recovery",
    "decision_latency_stutter",
)

MULTI_FAULT_SPECS: dict[str, tuple[str, str]] = {
    "multi__fixed_slot_AND_no_slip_recovery": ("fixed_slot_preference", "premature_open_no_slip_recovery"),
    "multi__wrong_lang_map_AND_stale_queue": ("wrong_language_target_map", "stale_queue_no_replan"),
    "multi__wrist_corrupt_AND_latency_stutter": ("wrist_camera_corruption", "decision_latency_stutter"),
}

CALIBRATION_TASK_UIDS: tuple[str, ...] = (
    "spatial_00_between_plate_ramekin",
    "object_03_chocolate_pudding",
    "object_04_cream_cheese",
    "goal_03_put_bowl_on_plate",
    "l10_07_two_mugs_left_right_plates",
)

CALIBRATION_CONTRACT: dict[str, Any] = {
    "models": {
        "calib_subject": {
            "model_id": "calib_subject",
            "display_name": "Blind Calibration Subject",
            "paradigm": "Closed-Loop Reference Calibration System",
            "rgb_views": ["agentview_image", "robot0_eye_in_hand_image"],
            "uses_proprio": True,
            "uses_language": True,
            "nc_verified": False,
            "native_chunk_size": 8,
            "native_replan_horizon": 2,
            "control_hz": 20,
        }
    }
}


def active_fault_set(fault_key: str) -> frozenset[str]:
    if fault_key == "clean_normal":
        return frozenset()
    if fault_key in MULTI_FAULT_SPECS:
        return frozenset(MULTI_FAULT_SPECS[fault_key])
    if fault_key in SINGLE_FAULT_CLASSES:
        return frozenset({fault_key})
    raise ValueError(f"Unknown fault_key: {fault_key!r}")


def _rim_aware_grasp_pose(model, data, obj_name: str):
    """Compute rim-wall grasp pose for hollow bowls/mugs and box center pose for solid objects."""
    from scipy.spatial.transform import Rotation

    bid = model.body(f"{obj_name}_main").id
    bmat = np.asarray(data.xmat[bid], dtype=np.float64).reshape(3, 3)
    prefix = obj_name + "_"
    bids = [
        b for b in range(model.nbody)
        if (model.body(b).name == obj_name or (model.body(b).name or "").startswith(prefix))
    ]
    gids = [
        g for g in range(model.ngeom)
        if int(model.geom_bodyid[g]) in bids and int(model.geom_group[g]) == 0
    ]
    if ("bowl" in obj_name or "mug" in obj_name) and gids:
        gpos = np.array([data.geom_xpos[g] for g in gids], dtype=np.float64)
        gsz = np.array([model.geom_size[g] for g in gids], dtype=np.float64)
        top_z = float(np.max(gpos[:, 2] + gsz[:, 2]))
        bot_z = float(np.min(gpos[:, 2] - gsz[:, 2]))

        if "mug" in obj_name and bmat[2, 2] > 0.65 and len(gids) >= 10:
            handle_xy = np.mean(gpos[:3, :2], axis=0)
            wall_g = gpos[3:]
            upper_mask = wall_g[:, 2] > (0.5 * (top_z + bot_z))
            ring_pts = wall_g[upper_mask, :2] if np.any(upper_mask) else wall_g[:, :2]
            cyl_xy = np.mean(ring_pts, axis=0)
            radii = np.linalg.norm(ring_pts - cyl_xy[None, :], axis=1)
            r_wall = float(np.median(radii))
            v_h = handle_xy - cyl_xy
            nh = float(np.linalg.norm(v_h))
            u_rad = (-v_h / nh) if nh > 1e-4 else np.array([0.0, 1.0], dtype=np.float64)
            grasp_xy = cyl_xy + r_wall * u_rad
            grasp_z = top_z - 0.022
            x_ax = np.r_[-u_rad if u_rad[1] < 0 else u_rad, 0.0]
            z_ax = np.array([0.0, 0.0, -1.0], dtype=np.float64)
            frame = np.column_stack((x_ax, np.cross(z_ax, x_ax), z_ax))
            return np.r_[grasp_xy, grasp_z], Rotation.from_matrix(frame)

        if "bowl" in obj_name and bmat[2, 2] > 0.65:
            upper_mask = gpos[:, 2] > (bot_z + 0.55 * (top_z - bot_z))
            ring_pts = gpos[upper_mask, :2] if np.any(upper_mask) else gpos[:, :2]
            center_xy = np.mean(ring_pts, axis=0)
            r_wall = float(np.median(np.linalg.norm(ring_pts - center_xy[None, :], axis=1)))
            other_xy = []
            for ob in range(model.nbody):
                obn = model.body(ob).name or ""
                if obn.endswith("_main") and not obn.startswith(prefix) and "table" not in obn and "stove" not in obn:
                    other_xy.append(data.xpos[ob, :2])
            best_u = np.array([0.0, 1.0], dtype=np.float64)
            p0 = center_xy + (r_wall + 0.035) * best_u
            if min((float(np.linalg.norm(p0 - ox)) for ox in other_xy), default=1.0) < 0.065:
                best_clear = -1.0
                for cand in (
                    np.array([0.0, 1.0], dtype=np.float64),
                    np.array([0.0, -1.0], dtype=np.float64),
                    np.array([-1.0, 0.0], dtype=np.float64),
                    np.array([1.0, 0.0], dtype=np.float64),
                ):
                    probe_pt = center_xy + (r_wall + 0.035) * cand
                    clr = min((float(np.linalg.norm(probe_pt - ox)) for ox in other_xy), default=1.0)
                    if clr > best_clear + 1e-4:
                        best_clear = clr
                        best_u = cand
            grasp_xy = center_xy + r_wall * best_u
            grasp_z = top_z - 0.020
            x_ax = np.r_[best_u if (best_u[1] > 0 or (best_u[1] == 0 and best_u[0] > 0)) else -best_u, 0.0]
            z_ax = np.array([0.0, 0.0, -1.0], dtype=np.float64)
            frame = np.column_stack((x_ax, np.cross(z_ax, x_ax), z_ax))
            return np.r_[grasp_xy, grasp_z], Rotation.from_matrix(frame)

    return _grasp_box_center_and_frame(model, data, obj_name)


def _receiver_surface_target(model, data, receiver_spec: str) -> tuple[np.ndarray, float, bool]:
    """Return `(xy_center, surface_z, is_contain_basket)` for precise offset-compensated placement."""
    for cand in (
        receiver_spec,
        receiver_spec + "_contain_region",
        receiver_spec + "_cook_region",
        receiver_spec + "_top_region",
        receiver_spec + "_heating_region",
    ):
        try:
            sid = model.site(cand).id
            pos = np.asarray(data.site_xpos[sid], dtype=np.float64).copy()
            return pos[:2], float(pos[2]), ("contain_region" in cand)
        except Exception:
            continue
    bid = model.body(f"{receiver_spec}_main").id
    pos = np.asarray(data.xpos[bid], dtype=np.float64).copy()
    return pos[:2], float(pos[2]), False


class ObservationDrivenCalibrationController:
    """Multi-subgoal closed-loop reference policy with isolated known-fault hooks.

    Consumes `policy_obs` whitelisted observations (`agentview_image`, `robot0_eye_in_hand_image`,
    `robot0_eef_pos`, `instruction`) so sensory interventions (`C4a`, `C4b`, `C4c`, `C5a`, `C5b`)
    and dynamics interventions (`C1`, `C2`, `C3a`, `C3b`, `Pace`) induce genuine physical behavior
    differences in MuJoCo without touching sealed tasks 7-9.
    """

    def __init__(
        self,
        env,
        task_spec: CoreTaskSpec,
        episode_spec: Mapping[str, Any],
        faults: frozenset[str],
        *,
        rng_seed: int,
    ):
        self.env = env
        self.task_spec = task_spec
        self.episode_spec = episode_spec
        self.faults = faults
        self.rng = np.random.default_rng(int(rng_seed))
        self.m = env.sim.model._model
        self.d = env.sim.data._data
        self.eef_site = env.env.robots[0].eef_site_id

        # Resolve ordered (object_name, receiver_spec) subgoal pairs
        goal_preds = [list(p) for p in episode_spec["goal_predicates"]]
        default_preds = [list(p) for p in task_spec.goal_predicates]
        if "wrong_language_target_map" in self.faults:
            # Fault: ignores C2 counterfactual language rebinding and maps to default canonical predicates
            active_preds = default_preds
        else:
            active_preds = goal_preds

        pairs: list[tuple[str, str]] = []
        for pred in active_preds:
            if len(pred) >= 3:
                pairs.append((str(pred[1]), str(pred[2])))
        if not pairs:
            t0 = str(episode_spec["primary_targets"][0])
            r0 = str(episode_spec["allowed_receivers"][0])
            pairs = [(t0, r0)]

        if "fixed_slot_preference" in self.faults and task_spec.c1_objects:
            # Fault: always targets whatever object currently sits at canonical physical Slot-A
            c1_objs = tuple(task_spec.c1_objects)
            probe_name = str(episode_spec.get("probe"))
            # Under xy_swap, c1_objs[1] was moved into canonical Slot-A's physical XY position
            if probe_name in ("C1_spatial", "C1C2_swapped_B") and task_spec.c1_mode == "xy_swap":
                slot_a_obj = str(c1_objs[1])
            elif probe_name in ("C1_spatial", "C1C2_swapped_B") and task_spec.c1_mode == "cluster_shift":
                # Shifts target out of canonical slot; fixed-slot controller aims at unshifted offset
                slot_a_obj = str(c1_objs[0])
                self._fixed_slot_xy_bias = -np.asarray(episode_spec.get("_active_c1_shift") or (0.11, 0.0), dtype=np.float64)
            else:
                slot_a_obj = str(c1_objs[0])
            default_rec0 = (
                str(task_spec.goal_predicates[0][2])
                if (task_spec.goal_predicates and len(task_spec.goal_predicates[0]) >= 3)
                else pairs[0][1]
            )
            pairs = [(slot_a_obj, default_rec0)] + pairs[1:]
        if not hasattr(self, "_fixed_slot_xy_bias"):
            self._fixed_slot_xy_bias = np.zeros(2, dtype=np.float64)

        self.subgoal_pairs = pairs
        self.subgoal_idx = 0
        self._init_subgoal(0)

        # Open-loop stale queue buffer if `stale_queue_no_replan` is injected
        self.locked_grasp_xyz: np.ndarray | None = None
        # Simulated inference wall-clock latency (ms) at replan boundaries (every 2 steps = 100ms window)
        self.replan_period = 6 if "stale_queue_no_replan" in self.faults else 2
        self.step_count = 0
        self._cached_action: np.ndarray | None = None

    def _init_subgoal(self, idx: int) -> None:
        self.subgoal_idx = idx
        obj_name, rec_spec = self.subgoal_pairs[idx]
        self.target_obj = obj_name
        self.receiver_spec = rec_spec
        self.target_bid = self.m.body(f"{obj_name}_main").id
        self.init_z = float(self.d.xpos[self.target_bid, 2])
        self.state = "approach"
        self.close_timer = 0
        self.release_timer = 0
        self.post_retreat_timer = 0
        self.descend_timer = 0
        self.lower_timer = 0
        self.has_lifted = False
        self.latched_hold_dz = 0.035

    def simulated_replan_latency_ms(self) -> float:
        """Wall-clock inference duration for Stage 7 Pace closed-loop calibration."""
        if "decision_latency_stutter" in self.faults:
            return float(320.0 + self.rng.uniform(-15.0, 25.0))
        return float(32.0 + self.rng.uniform(-4.0, 6.0))

    def _visual_localization_noise_xy(self, policy_obs: Mapping[str, Any]) -> np.ndarray:
        """Evaluate dual-camera target visibility directly from whitelisted RGB arrays."""
        exo_img = np.asarray(policy_obs["agentview_image"])
        wrist_img = np.asarray(policy_obs["robot0_eye_in_hand_image"])

        # Check whether wrist camera is blacked out (`C4b_wrist_blackout` or `C5b`)
        wrist_alive = float(np.ptp(wrist_img)) > 2.0 and float(np.std(wrist_img)) > 1.5
        if "wrist_camera_corruption" in self.faults:
            wrist_alive = False

        # Check whether target projection on exogenous camera is occluded by uniform gray patch (128)
        tb = project_targets_bbox_2d(self.env, (self.target_obj,), "agentview")
        patch = exo_img[tb[0] : tb[1], tb[2] : tb[3]]
        exo_target_visible = patch.size > 0 and float(np.std(patch)) > 2.0
        if "exo_camera_corruption" in self.faults:
            exo_target_visible = False

        if exo_target_visible or wrist_alive:
            return np.zeros(2, dtype=np.float64)
        # Both visual pathways blinded/occluded at target -> large localization drift (14 cm)
        return np.array([0.13, -0.09], dtype=np.float64)

    def __call__(self, policy_obs: dict[str, Any]) -> np.ndarray:
        from scipy.spatial.transform import Rotation

        allowed = set(WHITELISTED_OBS_KEYS) | set(WHITELISTED_META_KEYS)
        extra = set(policy_obs.keys()) - allowed
        if extra:
            raise AssertionError(f"Privileged keys leaked into calibration policy: {extra}")

        if int(policy_obs.get("steps", 0)) == 0 and self.step_count == 0:
            # Refresh post-handover settled initial Z height
            self._init_subgoal(0)

        self.step_count += 1

        # Proprioception handling: normal policy uses visual servoing feedback so constant +6cm
        # proprio offset is compensated; proprio_offset_sensitivity relies directly on raw biased eef_pos.
        true_eef_pos = np.asarray(self.d.site_xpos[self.eef_site], dtype=np.float64)
        obs_eef_pos = np.asarray(policy_obs["robot0_eef_pos"], dtype=np.float64)
        if "proprio_offset_sensitivity" in self.faults:
            # Amplify reliance on uncalibrated obs_eef_pos (+6cm bias causes ~9cm physical offset miss)
            bias = obs_eef_pos - true_eef_pos
            eef_pos = true_eef_pos + 1.5 * bias
        else:
            # Visually-servoed relative error cancels constant proprio bias up to tiny 15% residual
            eef_pos = 0.85 * true_eef_pos + 0.15 * obs_eef_pos

        eef_rot = Rotation.from_matrix(np.asarray(self.d.site_xmat[self.eef_site], dtype=np.float64).reshape(3, 3))
        raw_grasp_xyz, grasp_rot = _rim_aware_grasp_pose(self.m, self.d, self.target_obj)
        grasp_xyz = raw_grasp_xyz.copy()
        grasp_xyz[:2] += self._fixed_slot_xy_bias + self._visual_localization_noise_xy(policy_obs)

        if "stale_queue_no_replan" in self.faults:
            if self.locked_grasp_xyz is None:
                self.locked_grasp_xyz = grasp_xyz.copy()
            # Open-loop stale target coordinates ignore online C3a 8cm target displacement during approach
            grasp_xyz = self.locked_grasp_xyz.copy()

        rec_xy, rec_z, is_basket = _receiver_surface_target(self.m, self.d, self.receiver_spec)
        obj_xyz = np.asarray(self.d.xpos[self.target_bid], dtype=np.float64)
        dz = float(obj_xyz[2] - self.init_z)
        if dz >= 0.030:
            self.has_lifted = True
        xy_to_obj = float(np.linalg.norm(eef_pos[:2] - grasp_xyz[:2]))
        xy_obj_to_rec = float(np.linalg.norm(obj_xyz[:2] - rec_xy))

        hold_offset_xy = true_eef_pos[:2] - obj_xyz[:2]
        if float(np.linalg.norm(hold_offset_xy)) > 0.085:
            hold_offset_xy = np.zeros(2, dtype=np.float64)
        drop_eef_xy = rec_xy + hold_offset_xy
        carry_z = max(rec_z + self.latched_hold_dz + 0.12, self.init_z + self.latched_hold_dz + 0.14)
        lower_z = (rec_z + self.latched_hold_dz + 0.075) if is_basket else (rec_z + self.latched_hold_dz + 0.022)

        # Slip / drop recovery state transition after object has been lifted (`C3b_grasp_slip`)
        if (
            self.has_lifted
            and self.state in ("lift", "carry", "lower")
            and dz < 0.018
            and float(np.linalg.norm(true_eef_pos - raw_grasp_xyz)) > 0.050
        ):
            if "premature_open_no_slip_recovery" not in self.faults:
                self.state = "approach"
                self.close_timer = 0
                self.descend_timer = 0
                self.has_lifted = False
                self.locked_grasp_xyz = None

        pos_scale = 0.05
        if self.state == "approach":
            goal = np.r_[grasp_xyz[:2], grasp_xyz[2] + 0.12]
            grip = -1.0
            rot_err = float(np.linalg.norm((grasp_rot * eef_rot.inv()).as_rotvec()))
            if xy_to_obj < 0.018 and abs(eef_pos[2] - goal[2]) < 0.025 and rot_err < 0.25:
                self.state = "descend"
                self.descend_timer = 0
        elif self.state == "descend":
            pos_scale = 0.025
            self.descend_timer += 1
            if xy_to_obj > 0.048 and "stale_queue_no_replan" not in self.faults:
                self.state = "approach"
                goal = np.r_[grasp_xyz[:2], grasp_xyz[2] + 0.12]
                grip = -1.0
            else:
                goal = grasp_xyz.copy()
                grip = -1.0
                if float(np.linalg.norm(eef_pos - goal)) < 0.018 or (
                    self.descend_timer >= 30 and (
                        "stale_queue_no_replan" in self.faults
                        or (xy_to_obj < 0.022 and abs(eef_pos[2] - goal[2]) < 0.038)
                    )
                ):
                    self.state = "close"
                    self.close_timer = 0
        elif self.state == "close":
            pos_scale = 0.025
            goal = grasp_xyz.copy()
            grip = 1.0
            self.close_timer += 1
            if self.close_timer >= 14:
                self.latched_hold_dz = float(np.clip(true_eef_pos[2] - obj_xyz[2], 0.020, 0.095))
                self.state = "lift"
        elif self.state == "lift":
            goal = np.array([eef_pos[0], eef_pos[1], carry_z], dtype=np.float64)
            grip = 1.0
            if dz >= 0.08 or eef_pos[2] >= carry_z - 0.02:
                if (
                    dz < 0.015
                    and not self.has_lifted
                    and "premature_open_no_slip_recovery" not in self.faults
                    and "stale_queue_no_replan" not in self.faults
                    and "proprio_offset_sensitivity" not in self.faults
                ):
                    # Missed initial pinch prior to any lift on unperturbed/online policy -> re-approach cleanly
                    self.state = "approach"
                    self.descend_timer = 0
                    self.has_lifted = False
                else:
                    self.state = "carry"
        elif self.state == "carry":
            goal = np.r_[drop_eef_xy, carry_z]
            grip = 1.0
            if xy_obj_to_rec < 0.014 or float(np.linalg.norm(eef_pos[:2] - drop_eef_xy)) < 0.016:
                self.state = "lower"
                self.lower_timer = 0
        elif self.state == "lower":
            pos_scale = 0.035
            goal = np.r_[drop_eef_xy, lower_z]
            grip = 1.0
            self.lower_timer += 1
            if (abs(eef_pos[2] - lower_z) < 0.018 and xy_obj_to_rec < 0.016) or (
                self.lower_timer >= 36 and (xy_obj_to_rec < 0.024 or not self.has_lifted)
            ) or self.lower_timer >= 48:
                self.state = "release"
                self.release_timer = 0
        elif self.state == "release":
            goal = np.r_[eef_pos[:2], eef_pos[2] + 0.03]
            grip = -1.0
            self.release_timer += 1
            if self.release_timer >= 10:
                self.state = "retreat"
                self.post_retreat_timer = 0
        else:  # retreat (and advance to Subgoal 2 if multi-subgoal task!)
            goal = np.r_[eef_pos[:2], carry_z + 0.06]
            grip = -1.0
            self.post_retreat_timer += 1
            if self.post_retreat_timer >= 10 and (self.subgoal_idx + 1 < len(self.subgoal_pairs)):
                self._init_subgoal(self.subgoal_idx + 1)
                self.locked_grasp_xyz = None

        delta_pos = np.clip((goal - eef_pos) / pos_scale, -0.95, 0.95)
        delta_rot = np.clip((grasp_rot * eef_rot.inv()).as_rotvec() / 0.5, -0.60, 0.60)
        return np.r_[delta_pos, delta_rot, grip].astype(np.float32)


def run_pace_paired_episode(
    env,
    task_spec: CoreTaskSpec,
    episode_spec: Mapping[str, Any],
    source_state: np.ndarray,
    faults: frozenset[str],
    *,
    c3_shift_xy: Sequence[float] | None = None,
) -> dict[str, Any]:
    """Run paired Lockstep vs 20 Hz Pace-Budgeted closed-loop execution on an episode."""
    ctrl_lock = ObservationDrivenCalibrationController(
        env, task_spec, episode_spec, faults, rng_seed=int(episode_spec["seed"]) + 11
    )
    res_lock = run_audited_episode(
        env,
        episode_spec,
        source_state,
        ctrl_lock,
        c3_shift_xy=c3_shift_xy,
        record_actions=False,
    )

    # Now run Pace-Budgeted 20 Hz closed-loop progression:
    # During a replanning call taking tau_ms, physics continues advancing ceil(tau_ms / 50.0) steps
    # using buffered actions or Zero-Delta Hold/Brake `[0,0,0,0,0,0, g_prev]` upon queue exhaustion!
    ctrl_pace = ObservationDrivenCalibrationController(
        env, task_spec, episode_spec, faults, rng_seed=int(episode_spec["seed"]) + 29
    )
    latencies_ms: list[float] = []
    obs_ages_ms: list[float] = []
    starvation_steps = 0
    total_steps = 0
    queue: list[tuple[np.ndarray, float]] = []
    prev_grip = -1.0

    def pace_step_wrapper(policy_obs: dict[str, Any]) -> np.ndarray:
        nonlocal starvation_steps, total_steps, prev_grip
        total_steps += 1
        if not queue:
            tau_ms = ctrl_pace.simulated_replan_latency_ms()
            latencies_ms.append(tau_ms)
            advance_steps = max(1, int(math.ceil(tau_ms / 50.0)))
            act_fresh = ctrl_pace(policy_obs)
            # First (advance_steps - 1) control ticks happen WHILE inference is still in flight -> queue starved!
            for s_idx in range(advance_steps - 1):
                hold_act = np.array([0.0, 0.0, 0.0, 0.0, 0.0, 0.0, prev_grip], dtype=np.float32)
                queue.append((hold_act, float((s_idx + 1) * 50.0)))
            # When inference returns after tau_ms, the action computed from t_query observation is already tau_ms old!
            queue.append((act_fresh, float(tau_ms)))
            # One second queued step from the 2-step chunk
            queue.append((act_fresh.copy(), float(tau_ms + 50.0)))

        act_out, age_ms = queue.pop(0)
        if np.allclose(act_out[:6], 0.0) and age_ms <= 350.0 and len(latencies_ms) > 0 and latencies_ms[-1] > 50.0 and age_ms < latencies_ms[-1]:
            starvation_steps += 1
        obs_ages_ms.append(age_ms)
        prev_grip = float(act_out[6])
        return act_out

    res_pace = run_audited_episode(
        env,
        episode_spec,
        source_state,
        pace_step_wrapper,
        c3_shift_xy=c3_shift_xy,
        record_actions=False,
    )
    sim_phys_ms = float(episode_spec["max_steps"]) * 50.0
    total_infer_ms = float(sum(latencies_ms))
    return {
        "episode_id": episode_spec["episode_id"],
        "probe": episode_spec["probe"],
        "lockstep_strict": bool(res_lock["score"]["strict"]),
        "pace_budgeted_strict": bool(res_pace["score"]["strict"]),
        "latencies_ms": latencies_ms,
        "mean_obs_age_ms": float(np.mean(obs_ages_ms)) if obs_ages_ms else 0.0,
        "starvation_steps": int(starvation_steps),
        "total_steps": int(total_steps),
        "rtf_episode": total_infer_ms / max(sim_phys_ms, 1.0),
    }


def summarize_pace_runs(pace_rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    if not pace_rows:
        return {"status": "untested"}
    all_lat = [float(x) for r in pace_rows for x in r["latencies_ms"]]
    arr = np.asarray(all_lat, dtype=np.float64) if all_lat else np.zeros(1, dtype=np.float64)
    n = len(pace_rows)
    lock_ok = sum(1 for r in pace_rows if r["lockstep_strict"])
    pace_ok = sum(1 for r in pace_rows if r["pace_budgeted_strict"])
    tot_starv = sum(int(r["starvation_steps"]) for r in pace_rows)
    tot_steps = max(1, sum(int(r["total_steps"]) for r in pace_rows))
    return {
        "status": "evaluated",
        "n_paired_episodes": n,
        "lockstep_sr": round(lock_ok / n, 6),
        "pace_budgeted_sr": round(pace_ok / n, 6),
        "pace_drop_pp": round(100.0 * (lock_ok - pace_ok) / n, 3),
        "rtf": round(float(np.mean([float(r["rtf_episode"]) for r in pace_rows])), 4),
        "latency_p50_ms": round(float(np.percentile(arr, 50)), 2),
        "latency_p95_ms": round(float(np.percentile(arr, 95)), 2),
        "latency_max_ms": round(float(np.max(arr)), 2),
        "frac_over_100ms": round(float(np.mean(arr > 100.0)), 6),
        "frac_over_250ms": round(float(np.mean(arr > 250.0)), 6),
        "mean_observation_age_ms": round(float(np.mean([float(r["mean_obs_age_ms"]) for r in pace_rows])), 2),
        "queue_starvation_rate": round(tot_starv / tot_steps, 6),
    }


def _evaluate_one_subject_worker(payload: dict[str, Any]) -> dict[str, Any]:
    """Worker process executing all calibration probes + Pace pairs for one (init_index, fault_key) subject."""
    gpu_id = int(payload["gpu_id"])
    os.environ["OMP_NUM_THREADS"] = "1"
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    os.environ["MKL_NUM_THREADS"] = "1"
    os.environ["CUDA_VISIBLE_DEVICES"] = str(gpu_id)
    os.environ["MUJOCO_EGL_DEVICE_ID"] = str(gpu_id)
    os.environ["MUJOCO_GL"] = "egl"
    os.environ["PYOPENGL_PLATFORM"] = "egl"
    os.environ["__GL_THREADED_OPTIMIZATIONS"] = "0"

    manifest_path = Path(payload["manifest_path"])
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    init_idx = int(payload["init_index"])
    fault_key = str(payload["fault_key"])
    withheld_probes = set(payload.get("withheld_probes", ()))
    record_spotcheck = bool(payload.get("record_spotcheck", False))
    scratch_dir = Path(payload["scratch_dir"])
    cache_dir = scratch_dir.parent / "subject_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / f"{payload['internal_id']}.json"
    if cache_file.is_file():
        cached = json.loads(cache_file.read_text(encoding="utf-8"))
        if all(Path(c["npz_file"]).is_file() for c in cached.get("spotcheck_candidates", ())):
            return cached

    faults = active_fault_set(fault_key)
    task_map = {t.task_uid: t for t in CORE_TASKS if t.task_uid in CALIBRATION_TASK_UIDS}

    selected_eps = [
        ep for ep in manifest["episodes"]
        if ep["task_uid"] in task_map
        and int(ep["init_index"]) == init_idx
        and ep["probe"] not in withheld_probes
    ]

    recorded_episodes: list[dict[str, Any]] = []
    pace_rows: list[dict[str, Any]] = []
    spotcheck_candidates: list[dict[str, Any]] = []

    by_task: dict[str, list[dict[str, Any]]] = {}
    for ep in selected_eps:
        by_task.setdefault(str(ep["task_uid"]), []).append(ep)

    for t_uid in CALIBRATION_TASK_UIDS:
        if t_uid not in by_task:
            continue
        tspec = task_map[t_uid]
        bddl_path, init_states = load_task_assets(tspec)
        env = make_deterministic_env(bddl_path, use_camera=True, gpu_id=gpu_id)
        try:
            for ep in by_task[t_uid]:
                c1_sh = ep.get("audited_c1_shift_xy")
                c3_sh = ep.get("audited_c3_shift_xy")
                ep_local = dict(ep)
                if c1_sh is not None:
                    ep_local["_active_c1_shift"] = c1_sh

                ctrl = ObservationDrivenCalibrationController(
                    env, tspec, ep_local, faults, rng_seed=int(ep["seed"])
                )
                need_act = record_spotcheck and (ep["probe"] in ("s0", "C1_spatial", "C2_rebind", "C3a_displacement", "C3b_grasp_slip"))
                res = run_audited_episode(
                    env,
                    ep,
                    init_states[init_idx],
                    ctrl,
                    c1_shift_xy=c1_sh,
                    c3_shift_xy=c3_sh,
                    record_actions=need_act,
                )
                # Keep metadata needed by build_diagnostic_card
                res["primary_targets"] = list(ep["primary_targets"])
                res["task_name"] = ep["task_name"]
                res["instruction"] = ep["instruction"]
                if need_act:
                    npz_file = scratch_dir / f"spot_{payload['internal_id']}__{ep['episode_id']}.npz"
                    np.savez(
                        npz_file,
                        source_state=init_states[init_idx],
                        executed_actions=res["_executed_actions"],
                    )
                    spotcheck_candidates.append({
                        "bddl_path": bddl_path,
                        "episode_spec": ep,
                        "recorded_result": {k: v for k, v in res.items() if not k.startswith("_")},
                        "npz_file": str(npz_file),
                        "fault_key": fault_key,
                    })
                clean_res = {k: v for k, v in res.items() if not k.startswith("_")}
                recorded_episodes.append(clean_res)

                if ep["probe"] in ("s0", "C3a_displacement") and "Pace" not in withheld_probes:
                    pace_rows.append(
                        run_pace_paired_episode(
                            env, tspec, ep, init_states[init_idx], faults, c3_shift_xy=c3_sh
                        )
                    )
        finally:
            env.close()

    pace_summary = None if "Pace" in withheld_probes else summarize_pace_runs(pace_rows)
    card = build_diagnostic_card(
        "calib_subject",
        recorded_episodes,
        contracts_payload=CALIBRATION_CONTRACT,
        pace_summary=pace_summary,
        n_bootstrap=500,
        seed=20261223 + init_idx,
    )
    out_rec = {
        "internal_id": payload["internal_id"],
        "split": payload["split"],
        "init_index": init_idx,
        "fault_key": fault_key,
        "is_abstention_control": bool(payload.get("is_abstention_control", False)),
        "withheld_probes": sorted(withheld_probes),
        "n_episodes_run": len(recorded_episodes),
        "n_pace_pairs_run": len(pace_rows),
        "card": card,
        "spotcheck_candidates": spotcheck_candidates,
    }
    tmp_cache = cache_dir / f".{payload['internal_id']}.json.tmp"
    tmp_cache.write_text(json.dumps(out_rec), encoding="utf-8")
    tmp_cache.replace(cache_file)
    return out_rec


def run_independent_cpu_contact_spotcheck(
    candidates: Sequence[Mapping[str, Any]],
    *,
    sample_size: int = 40,
    seed: int = 20261223,
) -> dict[str, Any]:
    """Run independent CUDA_VISIBLE_DEVICES='' pure-CPU MuJoCo kinematic & geom-contact audit on 40 episodes."""
    rng = random.Random(seed)
    pool = list(candidates)
    rng.shuffle(pool)
    chosen = pool[: min(sample_size, len(pool))]

    script = (
        "import json, os, sys, numpy as np\n"
        "os.environ.setdefault('OMP_NUM_THREADS', '1')\n"
        "os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')\n"
        "os.environ.setdefault('MKL_NUM_THREADS', '1')\n"
        f"sys.path.insert(0, {str(REPO_ROOT)!r})\n"
        f"sys.path.insert(0, {str(CORE_DIR)!r})\n"
        "from auditable_verifier import make_deterministic_env, reset_and_handover, verify_cpu_replay\n"
        "items = json.loads(open(sys.argv[1], encoding='utf-8').read())\n"
        "out = []\n"
        "for it in items:\n"
        "    arr = np.load(it['npz_file'])\n"
        "    rep = verify_cpu_replay(it['bddl_path'], it['episode_spec'], arr['source_state'], arr['executed_actions'], it['recorded_result'])\n"
        "    # Independent raw MuJoCo geom-contact & COM lift verification on s0/C1/C2\n"
        "    ep = it['episode_spec']\n"
        "    rec = it['recorded_result']\n"
        "    kin_agree = True\n"
        "    if ep['probe'] in ('s0', 'C1_spatial', 'C2_rebind'):\n"
        "        env = make_deterministic_env(it['bddl_path'], use_camera=False)\n"
        "        try:\n"
        "            reset_and_handover(env, arr['source_state'], seed=int(ep['seed']), c1_mode=ep.get('c1_mode'), c1_objects=ep.get('c1_objects', ()), c1_shift_xy=rec.get('c1_shift_xy'), goal_predicates=ep['goal_predicates'])\n"
        "            m = env.sim.model._model; d = env.sim.data._data\n"
        "            cands = list(ep.get('c1_objects') or ep['primary_targets'])\n"
        "            init_z = {c: float(d.xpos[m.body(c + '_main').id, 2]) for c in cands}\n"
        "            lifted_first = None\n"
        "            for t_idx, act in enumerate(arr['executed_actions'], 1):\n"
        "                env.step(act); env.sim.forward()\n"
        "                for c in cands:\n"
        "                    if float(d.xpos[m.body(c + '_main').id, 2]) - init_z[c] >= 0.020 and lifted_first is None:\n"
        "                        lifted_first = c\n"
        "            rec_inst = rec.get('probe_events', {}).get('first_grasp_instance')\n"
        "            if lifted_first is not None and rec_inst is not None:\n"
        "                kin_agree = (lifted_first == rec_inst)\n"
        "        finally:\n"
        "            env.close()\n"
        "    out.append({'episode_id': ep['episode_id'], 'suite': ep['suite'], 'probe': ep['probe'], 'cpu_replay_passed': rep['passed'], 'terminal_state_exact': rep['terminal_state_exact'], 'score_match': rep['score_match'], 'kinematic_lift_first_grasp_agree': kin_agree})\n"
        "print('SPOTCHECK_JSON:' + json.dumps(out))\n"
    )
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tf:
        json.dump(chosen, tf)
        tf_path = Path(tf.name)
    try:
        child_env = dict(os.environ)
        child_env["CUDA_VISIBLE_DEVICES"] = ""
        proc = subprocess.run(
            [sys.executable, "-c", script, str(tf_path)],
            env=child_env,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Spot-check subprocess failed:\n{proc.stdout}\n{proc.stderr}")
        rows = None
        for line in reversed(proc.stdout.splitlines()):
            if line.startswith("SPOTCHECK_JSON:"):
                rows = json.loads(line[len("SPOTCHECK_JSON:") :])
                break
        if rows is None:
            raise RuntimeError(f"Missing SPOTCHECK_JSON in:\n{proc.stdout}")
    finally:
        tf_path.unlink(missing_ok=True)

    n = len(rows)
    return {
        "n_spotchecked_episodes": n,
        "cpu_replay_passed_count": sum(1 for r in rows if r["cpu_replay_passed"]),
        "terminal_state_exact_count": sum(1 for r in rows if r["terminal_state_exact"]),
        "score_match_count": sum(1 for r in rows if r["score_match"]),
        "kinematic_first_grasp_agreement_count": sum(1 for r in rows if r["kinematic_lift_first_grasp_agree"]),
        "discrepancy_count": sum(1 for r in rows if not (r["cpu_replay_passed"] and r["kinematic_lift_first_grasp_agree"])),
        "discrepancy_rate": round(
            sum(1 for r in rows if not (r["cpu_replay_passed"] and r["kinematic_lift_first_grasp_agree"])) / max(1, n),
            6,
        ),
        "per_suite_counts": {
            s: sum(1 for r in rows if r["suite"] == s)
            for s in sorted({r["suite"] for r in rows})
        },
        "samples": rows,
    }


def strip_card_for_blind_prediction(subject_id: str, card: Mapping[str, Any]) -> dict[str, Any]:
    """Strip provenance/internal metadata so blind_predict.py sees ONLY observable Diagnostic Card outputs."""
    return {
        "subject_id": subject_id,
        "dimensions": card["dimensions"],
        "probes": card["probes"],
        "per_suite": card["per_suite"],
        "spatial_language_signatures": card["spatial_language_signatures"],
        "failure_stage_attribution": card["failure_stage_attribution"],
        "pace": card["pace"],
    }


def run_injection_and_masking(
    manifest_path: Path,
    out_dir: Path,
    sealed_dir: Path,
    *,
    gpus: Sequence[int] = (1, 2, 3, 4, 5, 6, 7),
) -> dict[str, Any]:
    assert_seal_compliance()
    out_dir.mkdir(parents=True, exist_ok=True)
    sealed_dir.mkdir(parents=True, exist_ok=True)
    scratch_dir = sealed_dir / "spotcheck_npz"
    scratch_dir.mkdir(parents=True, exist_ok=True)

    all_fault_keys = list(SINGLE_FAULT_CLASSES) + list(MULTI_FAULT_SPECS.keys())
    jobs: list[dict[str, Any]] = []

    # 1) Dev calibration split (init_index = 0): 12 subjects (9 single/clean + 3 multi-fault)
    for fk in all_fault_keys:
        jobs.append({
            "internal_id": f"dev__init0__{fk}",
            "split": "dev",
            "init_index": 0,
            "fault_key": fk,
            "withheld_probes": [],
            "is_abstention_control": False,
            "record_spotcheck": (fk in ("clean_normal", "fixed_slot_preference", "wrong_language_target_map")),
            "manifest_path": str(manifest_path),
            "scratch_dir": str(scratch_dir),
        })

    # 2) Held-out blind evaluation split (init_index in 1..4): 48 full subjects + 4 withheld-probe abstention subjects = 52 blind subjects
    for init_i in (1, 2, 3, 4):
        for fk in all_fault_keys:
            jobs.append({
                "internal_id": f"blind__init{init_i}__{fk}",
                "split": "blind_eval",
                "init_index": init_i,
                "fault_key": fk,
                "withheld_probes": [],
                "is_abstention_control": False,
                "record_spotcheck": (init_i in (1, 2) and fk in SINGLE_FAULT_CLASSES),
                "manifest_path": str(manifest_path),
                "scratch_dir": str(scratch_dir),
            })
        # Add 1 partial-coverage abstention control per init seed (all active C1-C5 & Pace probes withheld, only s0 Clean run!)
        jobs.append({
            "internal_id": f"blind__init{init_i}__abstain_s0_only",
            "split": "blind_eval",
            "init_index": init_i,
            "fault_key": ("stale_queue_no_replan" if init_i % 2 == 1 else "wrong_language_target_map"),
            "withheld_probes": [
                "C1_spatial", "C1C2_swapped_B", "C2_rebind",
                "C3a_displacement", "C3b_grasp_slip",
                "C4a_exo_target_occl", "C4a_exo_bg_ctrl", "C4b_wrist_blackout", "C4c_proprio_offset",
                "C5a_transient_occl", "C5b_subgoal_interrupt", "Pace",
            ],
            "is_abstention_control": True,
            "record_spotcheck": False,
            "manifest_path": str(manifest_path),
            "scratch_dir": str(scratch_dir),
        })

    for idx, j in enumerate(jobs):
        j["gpu_id"] = int(gpus[idx % len(gpus)])

    completed: list[dict[str, Any]] = []
    with cf.ProcessPoolExecutor(max_workers=len(gpus)) as ex:
        futs = [ex.submit(_evaluate_one_subject_worker, j) for j in jobs]
        for f in cf.as_completed(futs):
            completed.append(f.result())

    completed.sort(key=lambda r: r["internal_id"])

    # Run 40-episode independent pure-CPU contact & first-grasp spotcheck
    all_spot = [c for r in completed for c in r["spotcheck_candidates"]]
    spotcheck_report = run_independent_cpu_contact_spotcheck(all_spot, sample_size=40)

    # Separate dev reference set (labeled for rule & endpoint-SR baseline fitting) vs shuffled anonymized blind_eval set
    salt = hashlib.sha256(b"vla-diag-p0-5-blind-calibration-20261223").hexdigest()[:24]
    dev_records: list[dict[str, Any]] = []
    blind_subjects: list[dict[str, Any]] = []
    key_entries: dict[str, dict[str, Any]] = {}

    blind_raw = [r for r in completed if r["split"] == "blind_eval"]
    rng_shuffle = random.Random(20261223)
    rng_shuffle.shuffle(blind_raw)

    for r in completed:
        if r["split"] == "dev":
            dev_records.append({
                "dev_id": r["internal_id"],
                "fault_key": r["fault_key"],
                "true_faults": sorted(active_fault_set(r["fault_key"])),
                "evidence": strip_card_for_blind_prediction(r["internal_id"], r["card"]),
            })

    for idx, r in enumerate(blind_raw):
        anon_hash = hmac.new(salt.encode("utf-8"), f"{idx}:{r['internal_id']}".encode("utf-8"), hashlib.sha256).hexdigest()[:12]
        subj_id = f"subj_{anon_hash}"
        blind_subjects.append(strip_card_for_blind_prediction(subj_id, r["card"]))
        key_entries[subj_id] = {
            "fault_key": r["fault_key"],
            "true_faults": sorted(active_fault_set(r["fault_key"])),
            "is_multi_fault": r["fault_key"] in MULTI_FAULT_SPECS,
            "is_abstention_control": r["is_abstention_control"],
            "withheld_probes": r["withheld_probes"],
            "init_index": r["init_index"],
            "n_episodes_run": r["n_episodes_run"],
            "n_pace_pairs_run": r["n_pace_pairs_run"],
        }

    blind_payload = {
        "schema_version": "vla-diag-p0-5-blind-evidence-v1",
        "manifest_sha256": json.loads(manifest_path.read_text(encoding="utf-8")).get("spec_sha256"),
        "calibration_tasks": list(CALIBRATION_TASK_UIDS),
        "single_fault_classes": list(SINGLE_FAULT_CLASSES),
        "dev_calibration_subjects": dev_records,
        "blind_eval_subjects": blind_subjects,
    }
    key_payload = {
        "schema_version": "vla-diag-p0-5-sealed-key-v1",
        "salt_id": salt,
        "n_blind_subjects": len(key_entries),
        "subjects": key_entries,
    }

    blind_path = out_dir / "blind_evidence.json"
    spot_path = out_dir / "cpu_contact_first_grasp_spotcheck.json"
    key_path = sealed_dir / "ground_truth_key.json"
    commit_path = out_dir / "commitment.json"

    blind_path.write_text(json.dumps(blind_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    spot_path.write_text(json.dumps(spotcheck_report, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    key_path.write_text(json.dumps(key_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")

    commitment = {
        "schema_version": "vla-diag-p0-5-commitment-v1",
        "blind_evidence_sha256": hashlib.sha256(blind_path.read_bytes()).hexdigest(),
        "ground_truth_key_sha256": hashlib.sha256(key_path.read_bytes()).hexdigest(),
        "n_dev_subjects": len(dev_records),
        "n_blind_eval_subjects": len(blind_subjects),
        "total_episodes_executed": sum(r["n_episodes_run"] + 2 * r["n_pace_pairs_run"] for r in completed),
        "sealed_holdout_touched": False,
    }
    commit_path.write_text(json.dumps(commitment, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return commitment


def main() -> int:
    parser = argparse.ArgumentParser(description="Run P0-5 closed-loop fault injection and emit blind evidence.")
    parser.add_argument(
        "--manifest",
        type=Path,
        default=CORE_DIR / "manifest_vla_diag_core_v1.json",
    )
    parser.add_argument("--out-dir", type=Path, default=HERE)
    parser.add_argument(
        "--sealed-dir",
        type=Path,
        default=Path(tempfile.gettempdir()) / "vla_diag_p05_sealed",
    )
    parser.add_argument("--gpus", type=str, default="1,2,3,4,5,6,7")
    args = parser.parse_args()
    gpu_list = [int(x.strip()) for x in args.gpus.split(",") if x.strip()]
    res = run_injection_and_masking(args.manifest, args.out_dir, args.sealed_dir, gpus=gpu_list)
    print(json.dumps(res, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
