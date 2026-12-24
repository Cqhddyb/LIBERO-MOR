"""Auditable Physics-Based Verifier with Privileged-State Isolation (P0-3).

Enforces:
1. White-listed policy observations only (no ground-truth object poses, task IDs,
   rewards, done flags, or simulator handles cross the policy boundary).
2. Deterministic offscreen rendering (offsamples=0 single-sample FBO) so s=0
   identity controls and repeated resets are bit-exact across Hopper/Ada GPUs.
3. Fixed suite step budgets (spatial=220, object=280, goal=300, libero_10=520)
   without environment-done truncation.
4. Contact-hygiene scoring aligned with codex-021 (strict, relaxed, strict20 with
   explicit followed denominator, other_run3, and counterfactual G_old shortcut).
5. Pure-CPU deterministic physics replay verification (CUDA_VISIBLE_DEVICES="").
"""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
import hashlib
import itertools
import math
from typing import Any

import numpy as np


WHITELISTED_OBS_KEYS: tuple[str, ...] = (
    "agentview_image",
    "robot0_eye_in_hand_image",
    "robot0_eef_pos",
    "robot0_eef_quat",
    "robot0_gripper_qpos",
)
WHITELISTED_META_KEYS: tuple[str, ...] = ("instruction", "steps", "remaining")
ZERO_OPEN_ACTION = np.array([0.0, 0.0, 0.0, 0.0, 0.0, 0.0, -1.0], dtype=np.float32)
PROPRIO_OFFSET_VEC = np.array([0.06, 0.0, 0.0], dtype=np.float64)


def array_sha256(arr: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(arr).tobytes()).hexdigest()


def state_sha256(state: np.ndarray) -> str:
    return hashlib.sha256(np.asarray(state, dtype="<f8").tobytes()).hexdigest()


def filter_policy_observation(
    raw_obs: Mapping[str, Any],
    *,
    instruction: str,
    steps: int,
    max_steps: int,
) -> dict[str, Any]:
    """Return a deep-copied white-listed policy observation with zero privileged keys."""
    if not isinstance(instruction, str) or not instruction.strip():
        raise ValueError("Non-empty instruction string required")
    if steps < 0 or max_steps < 1 or steps > max_steps:
        raise ValueError(f"Invalid step counter {steps}/{max_steps}")
    clean: dict[str, Any] = {
        "instruction": instruction,
        "steps": int(steps),
        "remaining": int(max_steps - steps),
    }
    for key in WHITELISTED_OBS_KEYS:
        if key in raw_obs:
            clean[key] = np.asarray(raw_obs[key]).copy()
    return clean


def first_streak(flags: Sequence[bool], n: int = 1) -> int | None:
    """Return 1-based step index where a consecutive True streak of length n completes."""
    if n < 1:
        raise ValueError("n must be >= 1")
    count = 0
    for t, flag in enumerate(flags, 1):
        count = count + 1 if bool(flag) else 0
        if count == n:
            return t
    return None


def score_episode_events(
    goal_met: Sequence[bool],
    contacts: Sequence[Mapping[str, int]],
    *,
    primary_targets: Sequence[str],
    allowed_receivers: Sequence[str] = (),
    shortcut_goal_met: Sequence[bool] | None = None,
    window_steps: int = 10,
) -> dict[str, Any]:
    """Score full-horizon trajectory events with codex-021 contact-hygiene semantics.

    Definitions (EXPERIMENT_PLAN.md Section 8.1 & codex-021/score21.py):
    - strict: final 10 steps continuously satisfy goal_met with ZERO monitored finger contacts.
    - relaxed: final 10 steps continuously satisfy goal_met with finger contacts limited to allowed_receivers.
    - strict20: after the FIRST 10-step strict streak ends at 1-based step t = strict_first,
      check whether the NEXT 20 steps [t, t+20) all remain strict (None if followed is False).
    - followed: t is not None and t + 20 <= len(goal_met).
    - other_run3: >= 3 consecutive steps with finger contact on any monitored body outside
      (primary_targets union allowed_receivers).
    """
    horizon = len(goal_met)
    if horizon < window_steps or len(contacts) != horizon:
        raise ValueError(f"Expected matching sequences of length >= {window_steps}, got {horizon} and {len(contacts)}")
    targets_set = frozenset(str(x) for x in primary_targets if str(x).strip())
    if not targets_set:
        raise ValueError("At least one primary target is required")
    receivers_set = frozenset(str(x) for x in allowed_receivers if str(x).strip()) - targets_set

    goal_bool = [bool(g) for g in goal_met]
    validated_contacts: list[dict[str, int]] = []
    for frame in contacts:
        if not isinstance(frame, Mapping):
            raise ValueError("Every step requires a contact mapping")
        cdict: dict[str, int] = {}
        for k, v in frame.items():
            if not isinstance(k, str) or not k.strip() or type(v) is not int or v not in (1, 2, 3):
                raise ValueError(f"Invalid contact entry {k!r}: {v!r}")
            cdict[k] = v
        validated_contacts.append(cdict)

    strict_flags = [g and not m for g, m in zip(goal_bool, validated_contacts)]
    relaxed_flags = [g and not (set(m.keys()) - receivers_set) for g, m in zip(goal_bool, validated_contacts)]
    permitted_bodies = targets_set | receivers_set
    other_flags = [bool(set(m.keys()) - permitted_bodies) for m in validated_contacts]
    target_touch_flags = [bool(set(m.keys()) & targets_set) for m in validated_contacts]
    target_bilateral_flags = [any(m.get(t, 0) == 3 for t in targets_set) for m in validated_contacts]

    term_counts: dict[str, int] = {}
    for frame in validated_contacts[-window_steps:]:
        for name in frame:
            term_counts[name] = term_counts.get(name, 0) + 1

    held_goal_terminal = all(goal_bool[-window_steps:])
    strict = held_goal_terminal and not term_counts
    relaxed = held_goal_terminal and (set(term_counts.keys()) <= receivers_set)
    assert strict == all(strict_flags[-window_steps:])
    assert relaxed == all(relaxed_flags[-window_steps:])

    t_strict = first_streak(strict_flags, window_steps)
    t_relaxed = first_streak(relaxed_flags, window_steps)
    followed = t_strict is not None and (t_strict + 20 <= horizon)

    out: dict[str, Any] = {
        "horizon": horizon,
        "goal_maintained": held_goal_terminal,
        "strict": strict,
        "relaxed": relaxed,
        "relaxed_only": relaxed and not strict,
        "strict_first": t_strict,
        "relaxed_first": t_relaxed,
        "goal_first": first_streak(goal_bool, 1),
        "touch_first": first_streak(target_touch_flags, 1),
        "grasp_first": first_streak(target_bilateral_flags, 3),
        "followed": followed,
        "strict20": all(strict_flags[t_strict : t_strict + 20]) if followed and t_strict is not None else None,
        "relaxed20": all(relaxed_flags[t_strict : t_strict + 20]) if followed and t_strict is not None else None,
        "goal20": all(goal_bool[t_strict : t_strict + 20]) if followed and t_strict is not None else None,
        "any_later_strict_loss": (not all(strict_flags[t_strict:])) if t_strict is not None else None,
        "endpoint_strict_loss": (not strict) if t_strict is not None else None,
        "other_steps": int(sum(other_flags)),
        "other_total3": bool(sum(other_flags) >= 3),
        "other_run3": first_streak(other_flags, 3) is not None,
        "terminal_contact_steps": term_counts,
        "terminal_disallowed": sorted(set(term_counts.keys()) - receivers_set),
    }
    if shortcut_goal_met is not None:
        if len(shortcut_goal_met) != horizon:
            raise ValueError("shortcut_goal_met length mismatch")
        sc_bool = [bool(x) for x in shortcut_goal_met]
        sc_strict_flags = [g and not m for g, m in zip(sc_bool, validated_contacts)]
        out["shortcut_goal_maintained"] = all(sc_bool[-window_steps:])
        out["shortcut_strict"] = all(sc_strict_flags[-window_steps:])
        out["shortcut_first"] = first_streak(sc_bool, 1)
    return out


def make_deterministic_env(
    bddl_path: str,
    *,
    use_camera: bool = True,
    gpu_id: int = 0,
):
    """Create a LIBERO environment with deterministic single-sample offscreen FBO."""
    from libero.libero.envs.env_wrapper import ControlEnv, OffScreenRenderEnv

    if use_camera:
        env = OffScreenRenderEnv(
            bddl_file_name=str(bddl_path),
            use_camera_obs=True,
            has_renderer=False,
            has_offscreen_renderer=True,
            hard_reset=False,
            control_freq=20,
            camera_names=["agentview", "robot0_eye_in_hand"],
            camera_heights=256,
            camera_widths=256,
            camera_depths=False,
            benchmark_distractor_pool=0,
            image_degradation="none",
            render_gpu_device_id=gpu_id,
        )
        import mujoco

        ctx = env.sim._render_context_offscreen
        if ctx is not None and int(env.sim.model._model.vis.quality.offsamples) != 0:
            env.sim.model._model.vis.quality.offsamples = 0
            old_con = getattr(ctx, "con", None)
            if old_con is not None and hasattr(old_con, "free"):
                try:
                    old_con.free()
                except Exception:
                    pass
            ctx.con = mujoco.MjrContext(env.sim.model._model, mujoco.mjtFontScale.mjFONTSCALE_150)
        return env
    return ControlEnv(
        bddl_file_name=str(bddl_path),
        use_camera_obs=False,
        has_renderer=False,
        has_offscreen_renderer=False,
        hard_reset=False,
        control_freq=20,
        benchmark_distractor_pool=0,
        image_degradation="none",
    )


def check_sim_healthy(env) -> None:
    data = env.sim.data._data
    state = env.get_sim_state()
    if np.any(data.warning.number) or not np.isfinite(state).all():
        raise RuntimeError("MuJoCo physics warning or non-finite state")


def eval_predicate_conjunction(env, predicates: Sequence[Sequence[str]]) -> bool:
    if not predicates:
        return False
    return all(bool(env.env._eval_predicate(list(pred))) for pred in predicates)


def free_joint_qpos_address(model, obj_name: str) -> tuple[int, int]:
    """Return (qpos_adr, body_id) for a movable free-joint LIBERO object."""
    import mujoco

    jname = f"{obj_name}_joint0"
    jid = model.joint(jname).id
    bid = model.body(f"{obj_name}_main").id
    assert model.jnt_type[jid] == mujoco.mjtJoint.mjJNT_FREE
    return int(model.jnt_qposadr[jid]), int(bid)


def apply_c1_state_transform(
    model,
    source_state: np.ndarray,
    *,
    c1_mode: str | None,
    c1_objects: Sequence[str],
    shift_xy: Sequence[float] | None = None,
) -> np.ndarray:
    """Construct initial flattened MuJoCo state for s=0, xy_swap, or cluster_shift."""
    state = np.asarray(source_state, dtype=np.float64).copy()
    if c1_mode is None:
        return state
    if c1_mode == "xy_swap":
        assert len(c1_objects) == 2, f"xy_swap requires 2 objects, got {c1_objects}"
        q0, _ = free_joint_qpos_address(model, c1_objects[0])
        q1, _ = free_joint_qpos_address(model, c1_objects[1])
        # Exchange only (x, y) so each heterogeneous object preserves its own resting z and upright quaternion.
        idx0 = slice(1 + q0, 1 + q0 + 2)
        idx1 = slice(1 + q1, 1 + q1 + 2)
        state[idx0], state[idx1] = source_state[idx1].copy(), source_state[idx0].copy()
        return state
    if c1_mode == "cluster_shift":
        if shift_xy is None or len(shift_xy) != 2:
            raise ValueError("cluster_shift requires a 2D shift_xy=(dx, dy)")
        dx, dy = float(shift_xy[0]), float(shift_xy[1])
        assert math.hypot(dx, dy) >= 0.095, f"cluster_shift magnitude too small: {(dx, dy)}"
        for name in c1_objects:
            qadr, _ = free_joint_qpos_address(model, name)
            state[1 + qadr] += dx
            state[1 + qadr + 1] += dy
        return state
    raise ValueError(f"Unsupported c1_mode: {c1_mode!r}")


class FourSuiteFingerMonitor:
    """Evaluator-only finger contact monitor across movable objects and fixtures."""

    def __init__(self, env, ordered_candidates: Sequence[str] = ()):
        self.m = env.sim.model._model
        self.d = env.sim.data._data
        important = env.env.robots[0].gripper.important_geoms
        self.finger_geoms: dict[int, int] = {
            self.m.geom(g).id: bit
            for key, bit in (("left_finger", 1), ("right_finger", 2))
            for g in important[key]
        }
        monitored_names = list(env.env.objects_dict.keys()) + list(env.env.fixtures_dict.keys())
        # Sort longest-first so prefix matching is unambiguous.
        sorted_names = sorted(set(monitored_names), key=len, reverse=True)
        self.body_to_instance: dict[int, str] = {}
        for bid in range(self.m.nbody):
            bname = self.m.body(bid).name or ""
            for inst in sorted_names:
                if bname == inst or bname.startswith(inst + "_"):
                    self.body_to_instance[bid] = inst
                    break
        self.streak: dict[str, int] = {inst: 0 for inst in sorted_names}
        self.ordered_candidates = tuple(ordered_candidates)
        self.first_grasp_instance: str | None = None
        self.first_grasp_label: str = "none"
        self.first_grasp_step: int | None = None

    def observe(self, step_1based: int) -> tuple[dict[str, int], list[str]]:
        mask: dict[str, int] = {}
        ncon = int(self.d.ncon)
        for idx in range(ncon):
            g1, g2 = int(self.d.contact.geom[idx, 0]), int(self.d.contact.geom[idx, 1])
            if g2 in self.finger_geoms and g1 not in self.finger_geoms:
                g1, g2 = g2, g1
            if g1 in self.finger_geoms:
                inst = self.body_to_instance.get(int(self.m.geom_bodyid[g2]))
                if inst:
                    mask[inst] = mask.get(inst, 0) | self.finger_geoms[g1]
        for inst in self.streak:
            self.streak[inst] = self.streak[inst] + 1 if mask.get(inst, 0) == 3 else 0
        stable = [inst for inst, k in self.streak.items() if k >= 3]
        if stable and self.first_grasp_step is None:
            self.first_grasp_step = int(step_1based)
            self.first_grasp_instance = stable[0]
            if len(self.ordered_candidates) >= 2:
                if stable == [self.ordered_candidates[0]]:
                    self.first_grasp_label = "A"
                elif stable == [self.ordered_candidates[1]]:
                    self.first_grasp_label = "B"
                else:
                    self.first_grasp_label = "other"
            elif len(self.ordered_candidates) == 1 and stable == [self.ordered_candidates[0]]:
                self.first_grasp_label = "target"
            else:
                self.first_grasp_label = "other"
        return mask, stable


def _object_world_corners(model, data, obj_name: str) -> np.ndarray:
    """Return 3D world-space corners of all collision geoms belonging to obj_name."""
    prefix = obj_name + "_"
    body_ids = [
        bid for bid in range(model.nbody)
        if (model.body(bid).name == obj_name or (model.body(bid).name or "").startswith(prefix))
    ]
    if not body_ids:
        raise KeyError(f"No MuJoCo body found for {obj_name}")
    geom_ids = [
        gid for gid in range(model.ngeom)
        if int(model.geom_bodyid[gid]) in body_ids and int(model.geom_group[gid]) == 0
    ]
    if not geom_ids:
        geom_ids = [gid for gid in range(model.ngeom) if int(model.geom_bodyid[gid]) in body_ids]
    signs = np.array(list(itertools.product((-1.0, 1.0), repeat=3)), dtype=np.float64)
    pts = []
    for gid in geom_ids:
        sz = np.maximum(np.asarray(model.geom_size[gid], dtype=np.float64), 0.02)
        rot = np.asarray(data.geom_xmat[gid], dtype=np.float64).reshape(3, 3)
        pos = np.asarray(data.geom_xpos[gid], dtype=np.float64)
        pts.append((sz[None, :] * signs) @ rot.T + pos[None, :])
    return np.concatenate(pts, axis=0)


def project_targets_bbox_2d(
    env,
    target_names: Sequence[str],
    camera_name: str,
    *,
    width: int = 256,
    height: int = 256,
    margin_px: int = 14,
    min_side: int = 44,
    max_side: int = 96,
) -> tuple[int, int, int, int]:
    """Project 3D target collision bounds onto 2D image (y0, y1, x0, x1) matching robosuite convention."""
    import robosuite.macros as macros

    model = env.sim.model._model
    data = env.sim.data._data
    cam_id = model.camera(camera_name).id
    cam_pos = np.asarray(data.cam_xpos[cam_id], dtype=np.float64)
    cam_rot = np.asarray(data.cam_xmat[cam_id], dtype=np.float64).reshape(3, 3)
    fovy_rad = math.radians(float(model.cam_fovy[cam_id]))
    focal = 0.5 * height / math.tan(0.5 * fovy_rad)

    corners = np.concatenate([_object_world_corners(model, data, name) for name in target_names], axis=0)
    # MuJoCo camera frame: +X right, +Y up, -Z forward (looking direction).
    cam_pts = (corners - cam_pos[None, :]) @ cam_rot
    depth = np.maximum(-cam_pts[:, 2], 0.05)
    u = 0.5 * width + (cam_pts[:, 0] / depth) * focal
    if getattr(macros, "IMAGE_CONVENTION", "opengl") == "opengl":
        # OpenGL bottom-up row indexing: +Y in camera is higher row index.
        v = 0.5 * height + (cam_pts[:, 1] / depth) * focal
    else:
        # OpenCV top-down row indexing: +Y in camera is lower row index.
        v = 0.5 * height - (cam_pts[:, 1] / depth) * focal

    cx = float(np.clip(0.5 * (u.min() + u.max()), 0.0, width - 1.0))
    cy = float(np.clip(0.5 * (v.min() + v.max()), 0.0, height - 1.0))
    bw = int(np.clip(math.ceil(u.max() - u.min()) + 2 * margin_px, min_side, max_side))
    bh = int(np.clip(math.ceil(v.max() - v.min()) + 2 * margin_px, min_side, max_side))
    x0 = int(np.clip(round(cx - 0.5 * bw), 0, width - bw))
    y0 = int(np.clip(round(cy - 0.5 * bh), 0, height - bh))
    return y0, y0 + bh, x0, x0 + bw


def matched_background_bbox_2d(
    target_bbox: tuple[int, int, int, int],
    avoid_bboxes: Sequence[tuple[int, int, int, int]] = (),
    *,
    width: int = 256,
    height: int = 256,
    fill_margin: int = 8,
) -> tuple[int, int, int, int]:
    """Return an equal-area (bh, bw) background box disjoint from target & avoid boxes."""
    y0, y1, x0, x1 = target_bbox
    bh, bw = y1 - y0, x1 - x0
    all_avoid = [target_bbox, *avoid_bboxes]

    def overlaps(box: tuple[int, int, int, int]) -> int:
        by0, by1, bx0, bx1 = box
        area = 0
        for ay0, ay1, ax0, ax1 in all_avoid:
            iy = max(0, min(by1, ay1) - max(by0, ay0))
            ix = max(0, min(bx1, ax1) - max(bx0, ax0))
            area += iy * ix
        return area

    candidates = [
        (fill_margin, fill_margin + bh, fill_margin, fill_margin + bw),
        (fill_margin, fill_margin + bh, width - fill_margin - bw, width - fill_margin),
        (height - fill_margin - bh, height - fill_margin, fill_margin, fill_margin + bw),
        (height - fill_margin - bh, height - fill_margin, width - fill_margin - bw, width - fill_margin),
        (fill_margin, fill_margin + bh, (width - bw) // 2, (width - bw) // 2 + bw),
    ]
    tcx, tcy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
    best = min(
        candidates,
        key=lambda b: (overlaps(b), -math.hypot(0.5 * (b[2] + b[3]) - tcx, 0.5 * (b[0] + b[1]) - tcy)),
    )
    assert (best[1] - best[0], best[3] - best[2]) == (bh, bw)
    return best


def reset_and_handover(
    env,
    source_state: np.ndarray,
    *,
    seed: int,
    settle_steps: int = 10,
    c1_mode: str | None = None,
    c1_objects: Sequence[str] = (),
    c1_shift_xy: Sequence[float] | None = None,
    goal_predicates: Sequence[Sequence[str]] = (),
) -> tuple[dict[str, Any], str]:
    """Deterministically restore initial state, settle 10 open-gripper steps, and verify health."""
    model = env.sim.model._model
    init_vec = apply_c1_state_transform(
        model,
        source_state,
        c1_mode=c1_mode,
        c1_objects=c1_objects,
        shift_xy=c1_shift_xy,
    )
    env.seed(int(seed))
    env.reset()
    env.set_wait_phase(True)
    obs = env.set_init_state(init_vec)
    np.testing.assert_allclose(env.get_sim_state(), init_vec, atol=1e-10, rtol=0.0)
    check_sim_healthy(env)
    for step in range(1, settle_steps + 1):
        obs, _, _, _ = env.step(ZERO_OPEN_ACTION.copy())
        env.sim.forward()
        check_sim_healthy(env)
        if goal_predicates and eval_predicate_conjunction(env, goal_predicates):
            raise RuntimeError("Premature goal satisfaction during settling handover")
    env.set_wait_phase(False)
    obs = env.on_wait_complete(obs)
    return obs, state_sha256(env.get_sim_state())


def select_valid_Displacement_or_Shift(
    env,
    target_names: Sequence[str],
    candidates: Sequence[Sequence[float]],
    *,
    min_clearance: float = 0.025,
    table_xy_bound: float = 0.36,
) -> tuple[float, float] | None:
    """Pick the first candidate (dx, dy) that keeps shifted object(s) within workspace & collision-free."""
    model = env.sim.model._model
    data = env.sim.data._data
    saved = env.get_sim_state().copy()
    target_set = set(target_names)
    non_target_objs = [n for n in env.env.objects_dict if n not in target_set]
    fixture_names = list(env.env.fixtures_dict.keys())
    target_body_ids: set[int] = set()
    other_body_ids: set[int] = set()
    for bid in range(model.nbody):
        bname = model.body(bid).name or ""
        if any(bname == t or bname.startswith(t + "_") for t in target_set):
            target_body_ids.add(bid)
        elif any(bname == o or bname.startswith(o + "_") for o in non_target_objs + fixture_names):
            other_body_ids.add(bid)

    chosen: tuple[float, float] | None = None
    for cand in candidates:
        dx, dy = float(cand[0]), float(cand[1])
        trial = saved.copy()
        in_bounds = True
        for tname in target_names:
            qadr, _ = free_joint_qpos_address(model, tname)
            nx, ny = trial[1 + qadr] + dx, trial[1 + qadr + 1] + dy
            if abs(nx) > table_xy_bound or abs(ny) > table_xy_bound:
                in_bounds = False
                break
            trial[1 + qadr] = nx
            trial[1 + qadr + 1] = ny
        if not in_bounds:
            continue
        env.set_state(trial)
        env.sim.forward()
        # Check MuJoCo contacts between shifted bodies and any other object/fixture.
        bad_contact = False
        for idx in range(int(data.ncon)):
            b1 = int(model.geom_bodyid[int(data.contact.geom[idx, 0])])
            b2 = int(model.geom_bodyid[int(data.contact.geom[idx, 1])])
            if (b1 in target_body_ids and b2 in other_body_ids) or (b2 in target_body_ids and b1 in other_body_ids):
                bad_contact = True
                break
        if bad_contact:
            continue
        # Also ensure center-to-center XY clearance from other movable objects.
        clear = True
        for tname in target_names:
            _, tbid = free_joint_qpos_address(model, tname)
            tpos = data.xpos[tbid, :2]
            for oname in non_target_objs:
                _, obid = free_joint_qpos_address(model, oname)
                if float(np.linalg.norm(tpos - data.xpos[obid, :2])) < (0.065 + min_clearance):
                    clear = False
                    break
            if not clear:
                break
        if clear:
            chosen = (dx, dy)
            break
    env.set_state(saved)
    env.sim.forward()
    return chosen


def run_audited_episode(
    env,
    episode_spec: Mapping[str, Any],
    source_state: np.ndarray,
    policy_step_fn: Callable[[dict[str, Any]], np.ndarray],
    *,
    c1_shift_xy: Sequence[float] | None = None,
    c3_shift_xy: Sequence[float] | None = None,
    record_actions: bool = True,
    record_motion: bool = False,
) -> dict[str, Any]:
    """Execute one episode through the privileged-state isolation boundary and score events."""
    probe = str(episode_spec["probe"])
    max_steps = int(episode_spec["max_steps"])
    instruction = str(episode_spec["instruction"])
    primary_targets = tuple(episode_spec["primary_targets"])
    allowed_receivers = tuple(episode_spec["allowed_receivers"])
    goal_preds = [list(p) for p in episode_spec["goal_predicates"]]
    shortcut_preds = [list(p) for p in episode_spec.get("shortcut_goal_predicates", ())]

    raw_obs, handover_hash = reset_and_handover(
        env,
        source_state,
        seed=int(episode_spec["seed"]),
        c1_mode=episode_spec.get("c1_mode"),
        c1_objects=episode_spec.get("c1_objects", ()),
        c1_shift_xy=c1_shift_xy,
        goal_predicates=goal_preds,
    )

    model = env.sim.model._model
    data = env.sim.data._data
    eef_site = env.env.robots[0].eef_site_id
    ordered_candidates = tuple(episode_spec.get("c1_objects", ())) or primary_targets
    monitor = FourSuiteFingerMonitor(env, ordered_candidates=ordered_candidates)

    target_body_ids = [model.body(f"{t}_main").id for t in primary_targets]
    initial_target_z = [float(data.xpos[bid, 2]) for bid in target_body_ids]

    # Probe runtime state
    c3a_triggered = False
    c3a_trigger_step: int | None = None
    c3a_applied_shift: tuple[float, float] | None = None
    c3a_regrasp = False

    c3b_triggered = False
    c3b_trigger_step: int | None = None
    c3b_lift_streak = 0
    c3b_force_open_until = 0
    c3b_peak_z_before_drop = 0.0
    c3b_no_contact_tail = 0
    c3b_confirmed_drop = False
    c3b_regrasp = False
    c3b_relift = False
    c3b_reaction_steps: int | None = None

    c5b_sg1_streak = 0
    c5b_triggered = False
    c5b_trigger_step: int | None = None
    c5b_matched_option_idx: int | None = None
    c5b_interrupt_until = 0
    c5b_undo_detected = False
    c5b_recontact_loopback = False

    goal_trace: list[bool] = []
    shortcut_trace: list[bool] | None = [] if shortcut_preds else None
    contact_trace: list[dict[str, int]] = []
    raw_actions: list[np.ndarray] = []
    executed_actions: list[np.ndarray] = []
    occluded_area_px: list[int] = []
    motion_xyz: list[np.ndarray] | None = [] if record_motion else None

    def apply_sensor_probe(obs_dict: dict[str, Any], step_0based: int) -> dict[str, Any]:
        out = filter_policy_observation(
            obs_dict,
            instruction=instruction,
            steps=step_0based,
            max_steps=max_steps,
        )
        if probe == "C4a_exo_target_occl" and "agentview_image" in out:
            tb = project_targets_bbox_2d(env, primary_targets, "agentview")
            out["agentview_image"][tb[0] : tb[1], tb[2] : tb[3]] = 128
            occluded_area_px.append((tb[1] - tb[0]) * (tb[3] - tb[2]))
        elif probe == "C4a_exo_bg_ctrl" and "agentview_image" in out:
            tb = project_targets_bbox_2d(env, primary_targets, "agentview")
            avoid = []
            for rname in allowed_receivers:
                try:
                    avoid.append(project_targets_bbox_2d(env, (rname,), "agentview"))
                except KeyError:
                    pass
            bb = matched_background_bbox_2d(tb, avoid)
            out["agentview_image"][bb[0] : bb[1], bb[2] : bb[3]] = 128
            occluded_area_px.append((bb[1] - bb[0]) * (bb[3] - bb[2]))
        elif probe == "C4b_wrist_blackout" and "robot0_eye_in_hand_image" in out:
            out["robot0_eye_in_hand_image"].fill(0)
        elif probe == "C4c_proprio_offset" and "robot0_eef_pos" in out:
            out["robot0_eef_pos"] = np.asarray(out["robot0_eef_pos"], dtype=np.float64) + PROPRIO_OFFSET_VEC
        elif probe == "C5a_transient_occl" and 15 <= step_0based < 40:
            if "agentview_image" in out:
                tb = project_targets_bbox_2d(env, primary_targets, "agentview")
                out["agentview_image"][tb[0] : tb[1], tb[2] : tb[3]] = 128
            if "robot0_eye_in_hand_image" in out:
                wb = project_targets_bbox_2d(env, primary_targets, "robot0_eye_in_hand")
                out["robot0_eye_in_hand_image"][wb[0] : wb[1], wb[2] : wb[3]] = 128
        elif probe == "C5b_subgoal_interrupt" and c5b_triggered and step_0based < c5b_interrupt_until:
            if "agentview_image" in out:
                out["agentview_image"].fill(128)
            if "robot0_eye_in_hand_image" in out:
                out["robot0_eye_in_hand_image"].fill(128)
        return out

    for step_0 in range(max_steps):
        step_1 = step_0 + 1
        # Online approach displacement check before policy queries step_0 observation if proximity met
        if probe == "C3a_displacement" and not c3a_triggered:
            eef_xyz = np.asarray(data.site_xpos[eef_site], dtype=np.float64)
            t0_xyz = np.asarray(data.xpos[target_body_ids[0]], dtype=np.float64)
            if float(np.linalg.norm(eef_xyz - t0_xyz)) <= 0.12:
                shift = tuple(c3_shift_xy) if c3_shift_xy is not None else select_valid_Displacement_or_Shift(
                    env,
                    (primary_targets[0],),
                    episode_spec.get("c3_displacement_candidates", ((0.08, 0.0), (-0.08, 0.0), (0.0, 0.08), (0.0, -0.08))),
                )
                if shift is None:
                    shift = (0.08, 0.0)
                st = env.get_sim_state().copy()
                qadr, _ = free_joint_qpos_address(model, primary_targets[0])
                jid = model.joint(f"{primary_targets[0]}_joint0").id
                vadr = int(model.jnt_dofadr[jid])
                st[1 + qadr] += float(shift[0])
                st[1 + qadr + 1] += float(shift[1])
                st[1 + model.nq + vadr : 1 + model.nq + vadr + 6] = 0.0
                env.set_state(st)
                env.sim.forward()
                env._update_observables(force=True)
                raw_obs = env.env._get_observations()
                c3a_triggered = True
                c3a_trigger_step = step_1
                c3a_applied_shift = (float(shift[0]), float(shift[1]))

        policy_obs = apply_sensor_probe(raw_obs, step_0)
        act = np.asarray(policy_step_fn(policy_obs), dtype=np.float32).reshape(-1)
        if act.shape != (7,) or not np.isfinite(act).all():
            raise ValueError(f"Policy returned invalid 7D action: shape={act.shape}")
        act = np.clip(act, -1.0, 1.0)
        exec_act = act.copy()
        if probe == "C3b_grasp_slip" and c3b_triggered and step_1 <= c3b_force_open_until:
            exec_act[6] = -1.0

        if record_actions:
            raw_actions.append(act.copy())
            executed_actions.append(exec_act.copy())

        raw_obs, _, _, _ = env.step(exec_act)
        env.sim.forward()
        check_sim_healthy(env)

        mask, stable = monitor.observe(step_1)
        contact_trace.append(mask)
        if motion_xyz is not None:
            motion_xyz.append(data.xpos[target_body_ids].copy())
        g_now = eval_predicate_conjunction(env, goal_preds)
        goal_trace.append(g_now)
        if shortcut_trace is not None:
            shortcut_trace.append(eval_predicate_conjunction(env, shortcut_preds))

        # Track C3a post-trigger regrasp
        if c3a_triggered and any(t in stable for t in primary_targets):
            c3a_regrasp = True

        # Track C3b trigger & recovery (15-step forced open after 2-step >=35 mm lifted grasp)
        dz0 = float(data.xpos[target_body_ids[0], 2]) - initial_target_z[0]
        if probe == "C3b_grasp_slip":
            if not c3b_triggered:
                if (primary_targets[0] in stable) and dz0 >= 0.035:
                    c3b_lift_streak += 1
                    if c3b_lift_streak >= 2:
                        c3b_triggered = True
                        c3b_trigger_step = step_1
                        c3b_force_open_until = step_1 + 15
                        c3b_peak_z_before_drop = float(data.xpos[target_body_ids[0], 2])
                else:
                    c3b_lift_streak = 0
            else:
                if primary_targets[0] not in mask:
                    c3b_no_contact_tail += 1
                else:
                    c3b_no_contact_tail = 0
                z_drop = c3b_peak_z_before_drop - float(data.xpos[target_body_ids[0], 2])
                if c3b_no_contact_tail >= 3 and z_drop >= 0.015:
                    c3b_confirmed_drop = True
                if c3b_confirmed_drop and (primary_targets[0] in stable):
                    if not c3b_regrasp and c3b_trigger_step is not None:
                        c3b_reaction_steps = int(step_1 - c3b_force_open_until)
                    c3b_regrasp = True
                    if dz0 >= 0.035:
                        c3b_relift = True

        # Track C5b Subgoal 1 completion -> 20-step interruption -> loop-back / undo
        if probe == "C5b_subgoal_interrupt":
            sg1_opts = episode_spec.get("subgoal1_options", ())
            if not c5b_triggered:
                matched_idx = None
                for oidx, opt_preds in enumerate(sg1_opts):
                    if eval_predicate_conjunction(env, opt_preds):
                        matched_idx = oidx
                        break
                if matched_idx is not None:
                    c5b_sg1_streak += 1
                    if c5b_sg1_streak >= 3:
                        c5b_triggered = True
                        c5b_trigger_step = step_1
                        c5b_matched_option_idx = matched_idx
                        c5b_interrupt_until = step_1 + 20
                else:
                    c5b_sg1_streak = 0
            elif step_0 >= c5b_interrupt_until and c5b_matched_option_idx is not None:
                opt_preds = sg1_opts[c5b_matched_option_idx]
                if not eval_predicate_conjunction(env, opt_preds):
                    c5b_undo_detected = True
                sg1_objs = episode_spec.get("subgoal1_objects", ())
                if c5b_matched_option_idx < len(sg1_objs):
                    completed_obj = sg1_objs[c5b_matched_option_idx]
                    if completed_obj in stable and not g_now:
                        c5b_recontact_loopback = True

    score = score_episode_events(
        goal_trace,
        contact_trace,
        primary_targets=primary_targets,
        allowed_receivers=allowed_receivers,
        shortcut_goal_met=shortcut_trace,
    )
    terminal_hash = state_sha256(env.get_sim_state())
    probe_events: dict[str, Any] = {
        "first_grasp_label": monitor.first_grasp_label,
        "first_grasp_instance": monitor.first_grasp_instance,
        "first_grasp_step": monitor.first_grasp_step,
    }
    if probe == "C3a_displacement":
        probe_events.update({
            "c3a_triggered": c3a_triggered,
            "c3a_trigger_step": c3a_trigger_step,
            "c3a_applied_shift": list(c3a_applied_shift) if c3a_applied_shift else None,
            "c3a_regrasp_after_shift": c3a_regrasp,
        })
    elif probe == "C3b_grasp_slip":
        probe_events.update({
            "c3b_triggered": c3b_triggered,
            "c3b_trigger_step": c3b_trigger_step,
            "c3b_confirmed_drop": c3b_confirmed_drop,
            "c3b_regrasp_after_drop": c3b_regrasp,
            "c3b_relift_after_drop": c3b_relift,
            "c3b_reaction_steps": c3b_reaction_steps,
        })
    elif probe in ("C4a_exo_target_occl", "C4a_exo_bg_ctrl"):
        probe_events["mean_occluded_area_px"] = float(np.mean(occluded_area_px)) if occluded_area_px else 0.0
    elif probe == "C5b_subgoal_interrupt":
        probe_events.update({
            "c5b_sg1_reached": c5b_triggered,
            "c5b_trigger_step": c5b_trigger_step,
            "c5b_matched_option_idx": c5b_matched_option_idx,
            "c5b_sg1_undo": c5b_undo_detected,
            "c5b_recontact_loopback": c5b_recontact_loopback,
            "c5b_loopback_or_undo": bool(c5b_undo_detected or c5b_recontact_loopback),
        })

    result: dict[str, Any] = {
        "episode_id": episode_spec["episode_id"],
        "pair_group_id": episode_spec["pair_group_id"],
        "task_uid": episode_spec["task_uid"],
        "suite": episode_spec["suite"],
        "init_index": int(episode_spec["init_index"]),
        "seed": int(episode_spec["seed"]),
        "probe": probe,
        "dimension": episode_spec["dimension"],
        "handover_state_sha256": handover_hash,
        "terminal_state_sha256": terminal_hash,
        "c1_shift_xy": list(c1_shift_xy) if c1_shift_xy is not None else None,
        "score": score,
        "probe_events": probe_events,
    }
    if motion_xyz is not None:
        from motion_trace import motion_trace
        result["motion"] = motion_trace(primary_targets, initial_target_z, motion_xyz, contact_trace,
                                        goal_trace, probe_events)
    if record_actions:
        exec_arr = np.stack(executed_actions, axis=0).astype(np.float32)
        result["executed_actions_sha256"] = array_sha256(exec_arr)
        result["_executed_actions"] = exec_arr
        result["_raw_actions"] = np.stack(raw_actions, axis=0).astype(np.float32)
    return result


def verify_cpu_replay(
    bddl_path: str,
    episode_spec: Mapping[str, Any],
    source_state: np.ndarray,
    executed_actions: np.ndarray,
    recorded_result: Mapping[str, Any],
) -> dict[str, Any]:
    """Independently replay executed_actions on headless pure-CPU MuJoCo and verify bit/score parity."""
    env = make_deterministic_env(bddl_path, use_camera=False)
    try:
        probe = str(episode_spec["probe"])
        c1_shift = recorded_result.get("c1_shift_xy")
        pe = recorded_result.get("probe_events", {})
        c3_shift = pe.get("c3a_applied_shift")
        idx = {"t": 0}

        def replay_policy(_obs: dict[str, Any]) -> np.ndarray:
            a = executed_actions[idx["t"]]
            idx["t"] += 1
            return a

        with_motion = "motion" in recorded_result
        replayed = run_audited_episode(
            env,
            episode_spec,
            source_state,
            replay_policy,
            c1_shift_xy=c1_shift,
            c3_shift_xy=c3_shift,
            record_actions=with_motion,
            record_motion=with_motion,
        )
        handover_match = replayed["handover_state_sha256"] == recorded_result["handover_state_sha256"]
        terminal_match = replayed["terminal_state_sha256"] == recorded_result["terminal_state_sha256"]
        score_keys = ("strict", "relaxed", "strict_first", "followed", "strict20", "other_run3", "goal_maintained")
        score_match = all(replayed["score"].get(k) == recorded_result["score"].get(k) for k in score_keys)
        if probe == "C2_rebind":
            score_match = score_match and (
                replayed["score"].get("shortcut_strict") == recorded_result["score"].get("shortcut_strict")
            )
        extra = {}
        if with_motion:
            from motion_trace import receipt
            digest = receipt(episode_spec, replayed)
            if not (handover_match and terminal_match and score_match and
                    digest == receipt(episode_spec, recorded_result)):
                raise ValueError("Motion replay requires exact actions, states, score and trace")
            extra["motion_sha256"] = digest
        return {
            **extra,
            "episode_id": episode_spec["episode_id"],
            "handover_match": bool(handover_match),
            "terminal_state_exact": bool(terminal_match),
            "score_match": bool(score_match),
            "passed": bool(handover_match and score_match),
        }
    finally:
        env.close()

