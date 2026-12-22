"""Stage 7 Three-Level Physical Cadence (`Pace`) Closed-Loop Engine (P0-7).

Implements the preregistered 20 Hz (`50.0 ms/step`) three-track paired protocol from
`EXPERIMENT_PLAN.md` Sections 1 & 2 and `2026-12-22-vla-diag-multimodel-and-pace.md`:

- Track A (`lockstep`): Simulator pauses while policy computes an action chunk of measured
  wall-clock duration `tau_infer_ms` (via `time.perf_counter_ns` around synchronized GPU
  forward pass). Never fabricates latency on historical logs.
- Track B (`synthetic_delay`): Controlled control-loop delay injection of `d` steps (`d=2` -> 100 ms,
  `d=5` -> 250 ms at 20 Hz) at every replanning boundary, decoupling pure phase lag from
  hardware compute speed.
- Track C (`pace_budgeted_realtime`): True physical-time progression during inference. Whenever
  replanning takes `tau_infer_ms` wall-clock milliseconds, the physical environment advances
  `n_adv = max(1, ceil(tau_infer_ms / 50.0))` steps at 20 Hz BEFORE the new chunk becomes
  available:
    1. Any unconsumed lookahead actions remaining in the overlap buffer execute first;
    2. Upon Queue Exhaustion (Queue Starvation), the robot executes the preregistered
       Zero-Delta Hold / Brake command `[0, 0, 0, 0, 0, 0, g_prev]` (preserving gripper open/close
       state while halting EEF translation/rotation, soft timeout cap = 2,500 ms = 50 steps);
    3. Once the new chunk arrives at `t_query + n_adv`, it is queued with its true initial
       `Observation Age` (`n_adv * 50.0` ms, increasing by `+50.0` ms per open-loop step consumed).

Reports:
- `lockstep_sr`, `synthetic_100ms_sr`, `synthetic_250ms_sr`, `pace_budgeted_sr`
- `rtf` (total GPU inference wall-clock time / simulated physical episode duration)
- Decision latency `P50 / P95 / Max (ms)`, `>100 ms` fraction, `>250 ms` fraction
- Mean & P95 `Observation Age (ms & steps)` at execution time
- `Queue Starvation Rate` (fraction of physical control steps executed under queue exhaustion)
- `Recovery Reaction Time (ms)` (wall-clock / physical control time from online `C3a` target
  displacement trigger to first corrective re-approach / re-grasp).
"""
from __future__ import annotations

from collections import deque
from collections.abc import Callable, Mapping, Sequence
import math
from typing import Any

import numpy as np


CONTROL_HZ: int = 20
STEP_BUDGET_MS: float = 1000.0 / CONTROL_HZ  # 50.0 ms
SOFT_TIMEOUT_MS: float = 2500.0  # 50 physical steps

PACE_REPRESENTATIVE_TASKS: tuple[str, ...] = (
    "spatial_00_between_plate_ramekin",
    "spatial_03_next_to_cookie_box",
    "object_03_chocolate_pudding",
    "object_05_ketchup",
    "goal_03_put_bowl_on_plate",
    "goal_06_put_cream_cheese_in_bowl",
    "l10_02_mug_microwave_close",
    "l10_07_two_mugs_left_right_plates",
)


def make_zero_delta_hold_action(prev_gripper: float) -> np.ndarray:
    """Preregistered queue-exhaustion hold/brake policy: zero EEF velocity + hold gripper state."""
    g = 1.0 if float(prev_gripper) > 0.0 else -1.0
    return np.array([0.0, 0.0, 0.0, 0.0, 0.0, 0.0, g], dtype=np.float32)


class PaceClosedLoopControllerAdapter:
    """Drives a chunk-producing policy under Lockstep, Synthetic Delay, or Real-Time Pace Budget.

    `chunk_infer_fn(policy_obs)` must return `(chunk_array_Hx7, infer_wall_ms)` where
    `chunk_array_Hx7` has shape `(replan_horizon, 7)` (the `replan_horizon` actions to execute
    before the next replan) and `infer_wall_ms` is the real measured wall-clock inference time in ms.
    """

    def __init__(
        self,
        chunk_infer_fn: Callable[[dict[str, Any]], tuple[np.ndarray, float]],
        *,
        mode: str,
        synthetic_delay_steps: int = 0,
        step_budget_ms: float = STEP_BUDGET_MS,
        soft_timeout_ms: float = SOFT_TIMEOUT_MS,
    ):
        if mode not in ("lockstep", "synthetic_delay", "pace_budgeted_realtime"):
            raise ValueError(f"Unsupported Pace mode: {mode!r}")
        if mode == "synthetic_delay" and synthetic_delay_steps < 0:
            raise ValueError("synthetic_delay_steps must be >= 0")
        self.chunk_infer_fn = chunk_infer_fn
        self.mode = mode
        self.synthetic_delay_steps = int(synthetic_delay_steps)
        self.step_budget_ms = float(step_budget_ms)
        self.soft_timeout_ms = float(soft_timeout_ms)

        self.exec_queue: deque[tuple[np.ndarray, float, bool]] = deque()
        # tuple: (action_7d, observation_age_ms, is_starvation_hold)
        self.prev_gripper: float = -1.0
        self.replan_latencies_ms: list[float] = []
        self.step_obs_ages_ms: list[float] = []
        self.step_starved_flags: list[bool] = []
        self.replan_trigger_steps: list[int] = []
        self.executed_history_since_replan: list[np.ndarray] = []
        self.step_index: int = 0

    def __call__(self, policy_obs: dict[str, Any]) -> np.ndarray:
        self.step_index += 1
        if not self.exec_queue:
            self.replan_trigger_steps.append(self.step_index)
            obs_with_hist = dict(policy_obs)
            obs_with_hist["_executed_since_last"] = [a.tolist() for a in self.executed_history_since_replan]
            self.executed_history_since_replan.clear()
            chunk_raw, infer_ms = self.chunk_infer_fn(obs_with_hist)
            chunk = np.asarray(chunk_raw, dtype=np.float32)
            if chunk.ndim == 1:
                chunk = chunk.reshape(1, -1)
            if chunk.ndim != 2 or chunk.shape[1] != 7 or chunk.shape[0] < 1:
                raise ValueError(f"Invalid policy chunk shape: {chunk.shape}")
            chunk = np.clip(chunk, -1.0, 1.0)
            capped_ms = min(max(0.0, float(infer_ms)), self.soft_timeout_ms)
            self.replan_latencies_ms.append(float(infer_ms))

            if self.mode == "lockstep":
                # Simulator waited for inference: first action executes at t_query (obs age = 0 ms)
                for k_idx, row in enumerate(chunk):
                    self.exec_queue.append((row.copy(), float(k_idx) * self.step_budget_ms, False))
            elif self.mode == "synthetic_delay":
                d = self.synthetic_delay_steps
                for s_idx in range(d):
                    hold = make_zero_delta_hold_action(self.prev_gripper)
                    self.exec_queue.append((hold, float(s_idx + 1) * self.step_budget_ms, True))
                base_age = float(d) * self.step_budget_ms
                for k_idx, row in enumerate(chunk):
                    self.exec_queue.append((row.copy(), base_age + float(k_idx) * self.step_budget_ms, False))
            else:  # pace_budgeted_realtime
                # Physics advances ceil(capped_ms / 50ms) steps from the moment observation was sampled.
                # Step 1 completes after 1 * 50ms; if capped_ms <= 50ms, n_adv = 1 -> 0 starvation steps,
                # action executes on the very next control tick with observation age = capped_ms!
                n_adv = max(1, int(math.ceil(capped_ms / self.step_budget_ms)))
                n_starve = max(0, n_adv - 1)
                for s_idx in range(n_starve):
                    hold = make_zero_delta_hold_action(self.prev_gripper)
                    self.exec_queue.append((hold, float(s_idx + 1) * self.step_budget_ms, True))
                for k_idx, row in enumerate(chunk):
                    self.exec_queue.append((row.copy(), capped_ms + float(k_idx) * self.step_budget_ms, False))

        act, age_ms, is_starved = self.exec_queue.popleft()
        self.executed_history_since_replan.append(np.asarray(act, dtype=np.float32).copy())
        self.step_obs_ages_ms.append(float(age_ms))
        self.step_starved_flags.append(bool(is_starved))
        self.prev_gripper = float(act[6])
        return act

    def episode_telemetry(self, *, c3a_trigger_step: int | None = None, c3a_regrasp_step: int | None = None) -> dict[str, Any]:
        n_steps = max(1, len(self.step_obs_ages_ms))
        phys_duration_ms = float(n_steps) * self.step_budget_ms
        total_infer_ms = float(sum(self.replan_latencies_ms))

        # Recovery reaction time after online C3a displacement trigger:
        # time from c3a_trigger_step to the next replanning completion (or regrasp if recorded)
        reaction_ms: float | None = None
        if c3a_trigger_step is not None:
            later_replans = [
                (t_rep, lat)
                for t_rep, lat in zip(self.replan_trigger_steps, self.replan_latencies_ms)
                if t_rep >= int(c3a_trigger_step)
            ]
            if later_replans:
                first_rep_step, first_rep_lat = later_replans[0]
                queue_wait_ms = float(first_rep_step - int(c3a_trigger_step)) * self.step_budget_ms
                if self.mode == "lockstep":
                    reaction_ms = queue_wait_ms
                elif self.mode == "synthetic_delay":
                    reaction_ms = queue_wait_ms + float(self.synthetic_delay_steps) * self.step_budget_ms
                else:
                    reaction_ms = queue_wait_ms + float(first_rep_lat)

        return {
            "mode": self.mode,
            "synthetic_delay_steps": self.synthetic_delay_steps,
            "n_steps": len(self.step_obs_ages_ms),
            "n_replans": len(self.replan_latencies_ms),
            "replan_latencies_ms": [round(x, 3) for x in self.replan_latencies_ms],
            "total_infer_wall_ms": round(total_infer_ms, 3),
            "simulated_physical_ms": round(phys_duration_ms, 3),
            "rtf_episode": round(total_infer_ms / phys_duration_ms, 6),
            "mean_observation_age_ms": round(float(np.mean(self.step_obs_ages_ms)), 3) if self.step_obs_ages_ms else 0.0,
            "p95_observation_age_ms": round(float(np.percentile(self.step_obs_ages_ms, 95)), 3) if self.step_obs_ages_ms else 0.0,
            "starvation_steps": int(sum(1 for f in self.step_starved_flags if f)),
            "queue_starvation_rate": round(sum(1 for f in self.step_starved_flags if f) / n_steps, 6),
            "recovery_reaction_time_ms": round(reaction_ms, 3) if reaction_ms is not None else None,
        }


def aggregate_pace_tracks(
    track_records: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    hardware_disclosure: Mapping[str, Any],
) -> dict[str, Any]:
    """Aggregate Lockstep, Synthetic-100ms, Synthetic-250ms, and Pace-Budgeted Real-Time tracks."""
    lock_rows = list(track_records.get("lockstep", ()))
    syn100_rows = list(track_records.get("synthetic_100ms", ()))
    syn250_rows = list(track_records.get("synthetic_250ms", ()))
    rt_rows = list(track_records.get("pace_budgeted_realtime", ()))

    if not lock_rows or not rt_rows:
        return {"status": "untested"}

    def _sr(rows: Sequence[Mapping[str, Any]]) -> float | None:
        if not rows:
            return None
        return round(sum(1 for r in rows if r["score"]["strict"]) / len(rows), 6)

    # Steady-state real GPU inference latencies from Lockstep + Real-Time tracks
    all_lat = [
        float(x)
        for r in (*lock_rows, *rt_rows)
        for x in r["pace_telemetry"]["replan_latencies_ms"]
    ]
    lat_arr = np.asarray(all_lat, dtype=np.float64) if all_lat else np.zeros(1, dtype=np.float64)

    total_infer_ms = sum(float(r["pace_telemetry"]["total_infer_wall_ms"]) for r in rt_rows)
    total_phys_ms = max(1.0, sum(float(r["pace_telemetry"]["simulated_physical_ms"]) for r in rt_rows))

    rt_ages = [float(r["pace_telemetry"]["mean_observation_age_ms"]) for r in rt_rows]
    rt_starv_steps = sum(int(r["pace_telemetry"]["starvation_steps"]) for r in rt_rows)
    rt_tot_steps = max(1, sum(int(r["pace_telemetry"]["n_steps"]) for r in rt_rows))
    rt_reactions = [
        float(r["pace_telemetry"]["recovery_reaction_time_ms"])
        for r in rt_rows
        if r["pace_telemetry"].get("recovery_reaction_time_ms") is not None
    ]
    lock_reactions = [
        float(r["pace_telemetry"]["recovery_reaction_time_ms"])
        for r in lock_rows
        if r["pace_telemetry"].get("recovery_reaction_time_ms") is not None
    ]

    lock_sr = _sr(lock_rows)
    rt_sr = _sr(rt_rows)
    syn100_sr = _sr(syn100_rows)
    syn250_sr = _sr(syn250_rows)

    return {
        "status": "evaluated",
        "control_hz": CONTROL_HZ,
        "step_budget_ms": STEP_BUDGET_MS,
        "queue_exhaustion_policy": "zero_delta_hold_preserve_gripper ([0,0,0,0,0,0,g_prev], soft_timeout=2500ms)",
        "hardware_and_deployment": dict(hardware_disclosure),
        "n_paired_episodes_per_track": len(rt_rows),
        "lockstep_sr": lock_sr,
        "synthetic_100ms_sr": syn100_sr,
        "synthetic_250ms_sr": syn250_sr,
        "pace_budgeted_sr": rt_sr,
        "pace_drop_pp": round(100.0 * (float(lock_sr) - float(rt_sr)), 2) if (lock_sr is not None and rt_sr is not None) else None,
        "rtf": round(total_infer_ms / total_phys_ms, 4),
        "latency_p50_ms": round(float(np.percentile(lat_arr, 50)), 2),
        "latency_p95_ms": round(float(np.percentile(lat_arr, 95)), 2),
        "latency_max_ms": round(float(np.max(lat_arr)), 2),
        "frac_over_100ms": round(float(np.mean(lat_arr > 100.0)), 6),
        "frac_over_250ms": round(float(np.mean(lat_arr > 250.0)), 6),
        "mean_observation_age_ms": round(float(np.mean(rt_ages)), 2) if rt_ages else 0.0,
        "mean_observation_age_steps": round(float(np.mean(rt_ages)) / STEP_BUDGET_MS, 3) if rt_ages else 0.0,
        "queue_starvation_rate": round(rt_starv_steps / rt_tot_steps, 6),
        "recovery_reaction_time_lockstep_ms": round(float(np.mean(lock_reactions)), 2) if lock_reactions else None,
        "recovery_reaction_time_realtime_ms": round(float(np.mean(rt_reactions)), 2) if rt_reactions else None,
    }
