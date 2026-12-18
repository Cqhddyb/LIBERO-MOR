"""Run the RUA bridge audit against the frozen 021 task-0/init-0 quartet."""

import argparse
import hashlib
import json
import math
import os
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "codex-021"))
sys.path.insert(0, str(HERE))

from bridge_v2 import Bridge, _axis_angle_between, _quat_multiply  # noqa: E402
from run21 import CELLS, TASK, Observer, camera_env, ev, gate, pixels, setup  # noqa: E402


PATTERNS = {
    "original_A": [1] * 280,
    "original_B": [10] * 28,
    "swapped_A": [20] * 14,
    "swapped_B": [7] * 40,
}


def digest(value):
    return hashlib.sha256(np.ascontiguousarray(value).tobytes()).hexdigest()


def reference_action_audit(work, cell, trusted):
    row, ref, source, old, _ = setup(work, cell)
    baseline = json.loads((work / cell / "record.json").read_bytes())["arms"]["E0"]
    pattern = PATTERNS[cell]
    assert sum(pattern) == 280
    env = camera_env()
    try:
        with np.load(trusted, allow_pickle=False) as vectors, np.load(work / cell / "actions.npz", allow_pickle=False) as saved:
            actions = saved["E0"]
            assert actions.shape == (280, 7) and np.isfinite(actions).all()
            obs, initial, diff = ev.restore(env, ref, row, source, vectors)
            assert initial == old["initial"] and pixels(obs) == old["inputs"]
            observer = Observer()
            observer.start(env, row)
            detector = ev.Fingers(env)
            target = row["target"]
            other = row["B"] if row["A"] == target else row["A"]
            states = hashlib.sha256()
            contacts = []
            sent = []
            done_t = None
            tail = 0

            def step(action):
                nonlocal done_t, tail, obs
                action = np.asarray(action, dtype=np.float32)
                sent.append(action.copy())
                new, _, done, _ = env.step(action.copy())
                env.sim.forward()
                ev.healthy(env)
                if done and done_t is None:
                    done_t = len(sent)
                state = env.get_sim_state()
                states.update(np.asarray(state, dtype="<f8").tobytes())
                mask, held = detector.observe()
                now = ev.inside(env, target), ev.inside(env, other)
                observer.record(mask, held, now)
                contacts.append({k: int(v) for k, v in mask.items()})
                tail = tail + 1 if now[0] and not mask else 0
                obs = new
                return new

            bridge = Bridge(row["instruction"], obs, step)
            initial_public = bridge.observation()
            forbidden = {"done", "reward", "success", "task", "source_done", "sim", "env", "target"}
            assert forbidden.isdisjoint(initial_public)
            assert set(initial_public) == {
                "instruction", "remaining", "steps", "call_index", "last_op", "last_status", *ev.INPUTS
            }
            initial_public_hashes = [ev.digest(initial_public[key]) for key in ev.INPUTS]
            offset = 0
            for size in pattern:
                result = bridge.request({"op": "actions", "actions": actions[offset:offset + size].tolist()})
                assert result["ok"] and result["executed_steps"] == size
                offset += size
            actual = np.stack(sent)
            matches = {
                "initial": initial == baseline["initial"],
                "inputs": initial_public_hashes == baseline["inputs"],
                "actions": digest(actual) == baseline["actions"],
                "states": states.hexdigest() == baseline["states"],
                "events": observer.runs == baseline["events"],
                "contacts": contacts == baseline["contacts"],
                "source_done": done_t == baseline["source_done"],
                "meter": bridge.steps == 280 and bridge.calls == len(pattern) and bridge.rejected_calls == 0,
            }
            return {
                "cell": cell,
                "block_pattern": sorted(set(pattern)),
                "calls": bridge.calls,
                "steps": bridge.steps,
                "initial_max_abs": float(diff),
                "matches": matches,
                "passed": all(matches.values()),
            }
    finally:
        env.close()


def axisangle_quat(vector):
    vector = np.asarray(vector, dtype=np.float64)
    angle = float(np.linalg.norm(vector))
    if angle < 1e-12:
        return np.array([0., 0., 0., 1.], dtype=np.float64)
    return np.r_[vector / angle * math.sin(angle / 2.0), math.cos(angle / 2.0)]


def pose_audit(work, cell, trusted):
    row, ref, source, old, _ = setup(work, cell)
    env = camera_env()
    try:
        with np.load(trusted, allow_pickle=False) as vectors:
            obs, initial, diff = ev.restore(env, ref, row, source, vectors)
            assert initial == old["initial"] and pixels(obs) == old["inputs"]

            def step(action):
                new, _, _, _ = env.step(np.asarray(action, dtype=np.float32).copy())
                env.sim.forward()
                ev.healthy(env)
                return new

            bridge = Bridge(row["instruction"], obs, step)
            origin = np.asarray(obs["robot0_eef_pos"], dtype=np.float64).copy()
            origin_quat = np.asarray(obs["robot0_eef_quat"], dtype=np.float64).copy()
            rotation = axisangle_quat([0., 0., math.radians(15.)])
            rotated_quat = _quat_multiply(rotation, origin_quat)
            sequence = [
                ("translate", origin + [0.020, 0., 0.], origin_quat, -1),
                ("rotate", origin + [0.020, 0., 0.], rotated_quat, -1),
                ("return_close", origin, origin_quat, 1),
            ]
            segments = []
            for name, target_pos, target_quat, grip in sequence:
                result = bridge.dispatch({
                    "op": "pose",
                    "xyz": target_pos.tolist(),
                    "quat": target_quat.tolist(),
                    "grip": grip,
                    "steps": 20,
                })
                assert result["ok"]
                current = bridge.observation()
                position_error = float(np.linalg.norm(current["robot0_eef_pos"] - target_pos))
                rotation_error = float(np.degrees(np.linalg.norm(
                    _axis_angle_between(target_quat, current["robot0_eef_quat"]))))
                segments.append({
                    "name": name,
                    "position_error_mm": position_error * 1000.0,
                    "rotation_error_deg": rotation_error,
                    "steps": result["executed_steps"],
                })
            say = bridge.dispatch({"op": "say", "channel": "progress", "text": "pose sequence complete"})
            before_stop = bridge.steps
            stop = bridge.dispatch({"op": "stop"})
            after_stop = bridge.dispatch({"op": "actions", "actions": [[0.] * 7]})
            matches = {
                "pose_position": max(x["position_error_mm"] for x in segments) <= 10.0,
                "pose_rotation": max(x["rotation_error_deg"] for x in segments) <= 5.0,
                "say_no_physics": say["ok"] and bridge.steps == before_stop,
                "stop_no_physics": stop["ok"] and bridge.stopped and bridge.steps == before_stop,
                "post_stop_rejected": not after_stop["ok"] and after_stop["error"] == "episode_ended" and bridge.steps == before_stop,
                "meter": bridge.steps == 60 and bridge.calls == 6 and bridge.accepted_calls == 5 and bridge.rejected_calls == 1,
            }
            return {
                "cell": cell,
                "initial_max_abs": float(diff),
                "segments": segments,
                "say_channel": bridge.messages[0]["channel"],
                "say_text_length": len(bridge.messages[0]["text"]),
                "calls": bridge.calls,
                "steps": bridge.steps,
                "rejected_calls": bridge.rejected_calls,
                "matches": matches,
                "passed": all(matches.values()),
            }
    finally:
        env.close()


def main(work):
    if os.environ.get("CUDA_VISIBLE_DEVICES") in (None, ""):
        raise RuntimeError("run the physical bridge audit on one visible GPU")
    trusted = gate(work)
    action_rows = []
    pose_rows = []
    for cell in CELLS:
        action_rows.append(reference_action_audit(work, cell, trusted))
        pose_rows.append(pose_audit(work, cell, trusted))
        print(cell, action_rows[-1]["passed"], pose_rows[-1]["passed"], flush=True)
    result = {
        "schema": "codex-022-rua-interface-v1",
        "formal_n": 0,
        "source_done_used_for_stop_or_score": False,
        "forbidden_observation_fields": ["done", "reward", "success", "task", "source_done", "sim", "env", "target"],
        "action_baseline": action_rows,
        "pose_tool": pose_rows,
        "accepted": all(row["passed"] for row in action_rows + pose_rows),
    }
    out = work / "summary.json"
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("work", type=Path)
    args = parser.parse_args()
    main(args.work)
