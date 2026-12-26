"""RoboTwin FastWAM continuation trace with an independent lift_pot checker.

The official RoboTwin evaluator stops at its first success.  This wrapper keeps
its task setup, policy RPC and action conversion, but after the first success
continues the same last action for a fixed physical-frame hold window.  The
checker reads only public task geometry (pot pose, TCP poses and contact-point
locations) and never imports the official ``eval_success`` as its score.

This is a physical-evidence collector.  A final benchmark result still needs a
fresh CPU/no-render replay of the archived actions and the replay digest.
"""
from __future__ import annotations

import argparse
import importlib
import math
from pathlib import Path
import sys
import time
from typing import Any, Mapping

HERE = Path(__file__).resolve().parent
# Remote execution keeps the Codex-050 runner beside this file.
for candidate in (HERE.parent / "codex-050",
                  HERE.parent / "codex-050-robotwin-fastwam-episode-evidence",
                  Path.cwd() / "experiments" / "codex-050"):
    if candidate.is_dir() and str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))
try:
    from run_fastwam_trace import TraceRecorder, digest, summarize  # type: ignore  # noqa: E402
except ImportError:
    from trace_runner import TraceRecorder, digest, summarize  # type: ignore  # noqa: E402


PROTOCOL = "vla-diag-robotwin-fastwam-independent-check-v1"
ADAPTER_REVISION = "c052000"
STRICT_HEIGHT_M = 0.82
STRICT_TCP_DISTANCE_M = 0.03
STRICT_UP_ALIGNMENT = 0.8
RELAXED_HEIGHT_M = 0.80
RELAXED_TCP_DISTANCE_M = 0.05
RELAXED_UP_ALIGNMENT = 0.7
WEAK_HEIGHT_M = 0.75
WEAK_TCP_DISTANCE_M = 0.10
WEAK_UP_ALIGNMENT = 0.5
DEFAULT_HOLD_FRAMES = 20
DEFAULT_MAX_HOLD_CALLS = 60


def _float_list(value: Any, length: int | None = None) -> list[float] | None:
    try:
        import numpy as np
        array = np.asarray(value, dtype=np.float64).reshape(-1)
        if length is not None and len(array) != length:
            return None
        if not np.isfinite(array).all():
            return None
        return [float(item) for item in array.tolist()]
    except (ImportError, TypeError, ValueError):
        return None


def _pose(actor: Any) -> dict[str, Any] | None:
    try:
        pose = actor.get_pose()
        return {"p": _float_list(pose.p, 3), "q": _float_list(pose.q, 4)}
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}


def _xyz(value: Any) -> list[float] | None:
    values = _float_list(value)
    return None if values is None or len(values) < 3 else values[:3]


def _distance(left: list[float] | None, right: list[float] | None) -> float | None:
    if left is None or right is None:
        return None
    try:
        return math.sqrt(sum((a - b) ** 2 for a, b in zip(left, right, strict=True)))
    except (TypeError, ValueError):
        return None


def _pot_up_alignment(quaternion: list[float] | None) -> float | None:
    if quaternion is None:
        return None
    try:
        # RoboTwin's utility handles SAPIEN's quaternion convention.  This
        # import is intentionally kept inside the checker so the local tests
        # do not need the simulator installed.
        from envs.utils import get_face_prod
        return float(get_face_prod(quaternion, [0, 0, 1], [0, 0, 1]))
    except Exception:
        try:
            # SAPIEN uses [w, x, y, z].  The z component of R @ ez is the
            # cosine alignment of the pot's local up axis with world up.
            w, x, y, z = quaternion
            return float(1.0 - 2.0 * (x * x + y * y))
        except (TypeError, ValueError):
            return None


def inspect_lift_pot(task_env: Any, *, official_check: bool | None = None,
                     physical_frame: int = 0, phase: str = "policy") -> dict[str, Any]:
    """Return a JSON-safe independent geometry snapshot for ``lift_pot``."""
    pot = getattr(task_env, "pot", None)
    pot_pose = _pose(pot) if pot is not None else None
    pot_position = None if pot_pose is None else _xyz(pot_pose.get("p"))
    try:
        left_tcp = _xyz(task_env.robot.get_left_tcp_pose())
    except Exception:
        left_tcp = None
    try:
        right_tcp = _xyz(task_env.robot.get_right_tcp_pose())
    except Exception:
        right_tcp = None
    try:
        left_contact = _xyz(pot.get_contact_point(0)) if pot is not None else None
    except Exception:
        left_contact = None
    try:
        right_contact = _xyz(pot.get_contact_point(1)) if pot is not None else None
    except Exception:
        right_contact = None

    height = None if pot_position is None else float(pot_position[2])
    left_distance = _distance(left_tcp, left_contact)
    right_distance = _distance(right_tcp, right_contact)
    up_alignment = _pot_up_alignment(None if pot_pose is None else pot_pose.get("q"))

    def all_bounded(height_limit: float, distance_limit: float,
                    alignment_limit: float) -> bool:
        return bool(
            height is not None and height > height_limit
            and left_distance is not None and left_distance < distance_limit
            and right_distance is not None and right_distance < distance_limit
            and up_alignment is not None and up_alignment > alignment_limit
        )

    contacts = None
    try:
        contacts = len(task_env.scene.get_contacts())
    except Exception:
        pass

    return {
        "physical_frame": int(physical_frame),
        "phase": str(phase),
        "official_check_return": None if official_check is None else bool(official_check),
        "pot_pose": pot_pose,
        "left_tcp_xyz": left_tcp,
        "right_tcp_xyz": right_tcp,
        "left_contact_xyz": left_contact,
        "right_contact_xyz": right_contact,
        "pot_height_m": height,
        "left_tcp_contact_distance_m": left_distance,
        "right_tcp_contact_distance_m": right_distance,
        "pot_up_alignment": up_alignment,
        "scene_contact_count": contacts,
        "components": {
            "strict": all_bounded(STRICT_HEIGHT_M, STRICT_TCP_DISTANCE_M, STRICT_UP_ALIGNMENT),
            "relaxed": all_bounded(RELAXED_HEIGHT_M, RELAXED_TCP_DISTANCE_M, RELAXED_UP_ALIGNMENT),
            "weak": all_bounded(WEAK_HEIGHT_M, WEAK_TCP_DISTANCE_M, WEAK_UP_ALIGNMENT),
        },
    }


class ContinuationTracker:
    def __init__(self, recorder: TraceRecorder, *, hold_frames: int,
                 max_hold_calls: int) -> None:
        self.recorder = recorder
        self.hold_frames_required = int(hold_frames)
        self.max_hold_calls = int(max_hold_calls)
        self.episode_armed = False
        self.capture_phase = "pre_success"
        self.physical_frame = 0
        self.setup_count = 0
        self.first_success_frame: int | None = None
        self.hold_action_calls = 0

    def arm_after_setup(self) -> None:
        self.setup_count += 1
        self.episode_armed = True
        self.capture_phase = "policy"
        self.physical_frame = 0
        self.first_success_frame = None
        self.hold_action_calls = 0

    def disarm_for_setup(self) -> None:
        self.setup_count += 1
        self.episode_armed = False
        self.capture_phase = "expert_check"

    def state(self, task_env: Any, *, official_check: bool | None) -> dict[str, Any] | None:
        if not self.episode_armed:
            return None
        self.physical_frame += 1
        snapshot = inspect_lift_pot(
            task_env, official_check=official_check,
            physical_frame=self.physical_frame, phase=self.capture_phase,
        )
        self.recorder._event("physical_state", **snapshot)  # noqa: SLF001
        if snapshot["components"]["strict"] and self.first_success_frame is None:
            self.first_success_frame = self.physical_frame
        return snapshot

    def hold_frame_count(self) -> int:
        return sum(
            event.get("kind") == "physical_state" and event.get("phase") == "terminal_hold"
            for event in self.recorder.events
        )

    def finalize(self) -> dict[str, Any]:
        states = [event for event in self.recorder.events if event.get("kind") == "physical_state"]
        hold_states = [event for event in states if event.get("phase") == "terminal_hold"]
        last = states[-1] if states else None
        strict_ever = any(event.get("components", {}).get("strict") is True for event in states)
        relaxed_ever = any(event.get("components", {}).get("relaxed") is True for event in states)
        weak_ever = any(event.get("components", {}).get("weak") is True for event in states)
        observed = len(hold_states)
        last_window = hold_states[-self.hold_frames_required:] if observed >= self.hold_frames_required else hold_states
        strict20 = bool(
            observed >= self.hold_frames_required
            and len(last_window) == self.hold_frames_required
            and all(event.get("components", {}).get("strict") is True for event in last_window)
        )
        terminal_strict = bool(last_window and all(
            event.get("components", {}).get("strict") is True for event in last_window
        ))
        return {
            "protocol": PROTOCOL,
            "geometry": "RoboTwin lift_pot",
            "thresholds": {
                "strict": {"height_m_gt": STRICT_HEIGHT_M,
                           "tcp_contact_distance_m_lt": STRICT_TCP_DISTANCE_M,
                           "pot_up_alignment_gt": STRICT_UP_ALIGNMENT},
                "relaxed": {"height_m_gt": RELAXED_HEIGHT_M,
                             "tcp_contact_distance_m_lt": RELAXED_TCP_DISTANCE_M,
                             "pot_up_alignment_gt": RELAXED_UP_ALIGNMENT},
                "weak": {"height_m_gt": WEAK_HEIGHT_M,
                          "tcp_contact_distance_m_lt": WEAK_TCP_DISTANCE_M,
                          "pot_up_alignment_gt": WEAK_UP_ALIGNMENT},
            },
            "first_strict_frame": self.first_success_frame,
            "strict_ever": strict_ever,
            "relaxed_ever": relaxed_ever,
            "weak_ever": weak_ever,
            "terminal_hold": {
                "required_physical_frames": self.hold_frames_required,
                "observed_physical_frames": observed,
                "hold_action_calls": self.hold_action_calls,
                "all_observed_strict": terminal_strict,
            },
            "strict": strict_ever,
            "strict20": strict20,
            "relaxed": relaxed_ever,
            "weak": weak_ever,
            "last_state": None if last is None else {
                key: value for key, value in last.items()
                if key in ("physical_frame", "phase", "pot_height_m",
                           "left_tcp_contact_distance_m", "right_tcp_contact_distance_m",
                           "pot_up_alignment", "components")
            },
            "score_admitted": False,
            "admission_blocker": "cpu_no_render_replay_not_attached",
        }


def _record_action(recorder: TraceRecorder, tracker: ContinuationTracker,
                   original_take_action, call_args: tuple[Any, ...],
                   call_kwargs: Mapping[str, Any], *, source: str) -> Any:
    value = call_args[0] if call_args else call_kwargs.get("action")
    started = time.perf_counter()
    try:
        result = original_take_action(*call_args, **call_kwargs)
    except BaseException as exc:
        recorder.action(value, call_args, call_kwargs,
                        elapsed_s=time.perf_counter() - started, error=exc)
        recorder.events[-1]["source"] = source
        raise
    recorder.action(value, call_args, call_kwargs,
                    elapsed_s=time.perf_counter() - started, result=result)
    recorder.events[-1]["source"] = source
    return result


def traced_eval_remote_policy(original, task_name, task_env, args, model_client, st_seed,
                             *, usr_args, test_num=100, video_size=None,
                             instruction_type=None, hold_frames=DEFAULT_HOLD_FRAMES,
                             max_hold_calls=DEFAULT_MAX_HOLD_CALLS):
    trace_path = usr_args.get("trace_path")
    if not trace_path:
        raise RuntimeError("trace_path must be passed through --additional_info")
    # TraceRecorder is reused from Codex-050 for its canonical JSON event
    # implementation.  Override its module-level identity so this physical
    # continuation cannot be mistaken for a Codex-050 stop-at-first-success
    # trace.
    trace_module = sys.modules[TraceRecorder.__module__]
    trace_module.PROTOCOL = PROTOCOL
    trace_module.ADAPTER_REVISION = ADAPTER_REVISION
    recorder = TraceRecorder(trace_path, {
        "task_name": task_name,
        "task_config": usr_args.get("task_config", "demo_clean"),
        "policy_name": usr_args.get("policy_name"),
        "policy_server": {"host": usr_args.get("host"), "port": int(usr_args.get("port")),
                          "protocol": usr_args.get("protocol")},
        "seed_base": int(st_seed), "test_num": int(test_num),
        "instruction_type": instruction_type,
        "action_type": usr_args.get("action_type", "joint"),
        "frequency": usr_args.get("frequency"), "device_id": usr_args.get("device_id"),
        "continuation": {"hold_frames": int(hold_frames), "max_hold_calls": int(max_hold_calls),
                         "source": "repeat_last_policy_action_after_first_strict_success"},
    })
    tracker = ContinuationTracker(recorder, hold_frames=hold_frames, max_hold_calls=max_hold_calls)
    original_get_obs = task_env.get_obs
    original_take_action = task_env.take_action
    original_check_success = task_env.check_success
    original_setup_demo = task_env.setup_demo
    original_call = model_client.call
    expert_check = str(usr_args.get("expert_check", "true")).lower() not in ("0", "false", "no")

    def traced_setup_demo(*call_args: Any, **call_kwargs: Any) -> Any:
        result = original_setup_demo(*call_args, **call_kwargs)
        # With expert_check enabled, the first setup is the privileged expert
        # feasibility pass and the second is the policy episode.  With it
        # disabled, the first setup is the policy episode.
        if expert_check:
            if tracker.setup_count % 2 == 0:
                tracker.disarm_for_setup()
            else:
                tracker.arm_after_setup()
        else:
            tracker.arm_after_setup()
        return result

    def traced_check_success(*call_args: Any, **call_kwargs: Any) -> Any:
        result = original_check_success(*call_args, **call_kwargs)
        tracker.state(task_env, official_check=bool(result))
        return result

    def traced_get_obs(*call_args: Any, **call_kwargs: Any) -> Any:
        started = time.perf_counter()
        try:
            result = original_get_obs(*call_args, **call_kwargs)
        except BaseException:
            recorder.observation({"error": "get_obs_failed"}, elapsed_s=time.perf_counter() - started)
            raise
        recorder.observation(result, elapsed_s=time.perf_counter() - started)
        return result

    def traced_take_action(*call_args: Any, **call_kwargs: Any) -> Any:
        result = _record_action(recorder, tracker, original_take_action,
                                call_args, call_kwargs, source="policy")
        if not tracker.episode_armed or not bool(getattr(task_env, "eval_success", False)):
            return result
        # The official evaluator would stop here.  Continue with the same
        # absolute qpos action until the checker has observed 20 physical
        # frames, while preserving the first-success flag for the official loop.
        tracker.capture_phase = "terminal_hold"
        while tracker.hold_frame_count() < tracker.hold_frames_required \
                and tracker.hold_action_calls < tracker.max_hold_calls:
            task_env.eval_success = False
            tracker.hold_action_calls += 1
            _record_action(recorder, tracker, original_take_action,
                           call_args, call_kwargs, source="terminal_hold")
        task_env.eval_success = True
        return result

    def traced_call(*call_args: Any, **call_kwargs: Any) -> Any:
        name = call_kwargs.get("func_name")
        if name is None and call_args:
            name = call_args[0]
        started = time.perf_counter()
        try:
            result = original_call(*call_args, **call_kwargs)
        except BaseException as exc:
            recorder.rpc(str(name), elapsed_s=time.perf_counter() - started, error=exc)
            raise
        recorder.rpc(str(name), elapsed_s=time.perf_counter() - started, result=result)
        return result

    task_env.setup_demo = traced_setup_demo
    task_env.check_success = traced_check_success
    task_env.get_obs = traced_get_obs
    task_env.take_action = traced_take_action
    model_client.call = traced_call
    try:
        result = original(task_name, task_env, args, model_client, st_seed,
                          usr_args=usr_args, test_num=test_num,
                          video_size=video_size, instruction_type=instruction_type)
        recorder.finish(result=result)
        recorder.outcome["independent_check"] = tracker.finalize()
        return result
    except BaseException as exc:
        recorder.finish(error=exc)
        recorder.outcome["independent_check"] = tracker.finalize()
        raise
    finally:
        task_env.setup_demo = original_setup_demo
        task_env.check_success = original_check_success
        task_env.get_obs = original_get_obs
        task_env.take_action = original_take_action
        model_client.call = original_call
        recorder.write()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--trace-path", required=True)
    parser.add_argument("--hold-frames", type=int, default=DEFAULT_HOLD_FRAMES)
    parser.add_argument("--max-hold-calls", type=int, default=DEFAULT_MAX_HOLD_CALLS)
    known, remainder = parser.parse_known_args(argv)
    if known.hold_frames < 1 or known.max_hold_calls < known.hold_frames:
        parser.error("max-hold-calls must be >= hold-frames >= 1")
    root = Path.cwd().resolve()
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    runner = importlib.import_module("scripts.eval_policy_xpolicylab")
    original = runner.eval_remote_policy
    runner.eval_remote_policy = lambda *args, **kwargs: traced_eval_remote_policy(
        original, *args, hold_frames=known.hold_frames,
        max_hold_calls=known.max_hold_calls, **kwargs)
    old_argv = sys.argv
    try:
        sys.argv = [old_argv[0], *remainder]
        usr_args = runner.parse_args()
        usr_args["trace_path"] = str(Path(known.trace_path).expanduser().resolve())
        runner.main(usr_args)
    finally:
        sys.argv = old_argv
        runner.eval_remote_policy = original
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
