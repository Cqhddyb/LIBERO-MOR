"""Compare production-like and CPU/no-render replay physics for Codex 061.

This is a diagnostic, score-free experiment.  It deliberately does not load a
policy.  It replays recorded actions in OffScreenRenderEnv and ControlEnv with
identical task, init state, seed, wait phase, perturbation schedule, and action
trace, then reports the first divergence in simulator state.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
from typing import Any, Mapping, Sequence

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SCRIPTS = ROOT / "scripts"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from execute_benchmark import _load_states, required_distractor_pool  # noqa: E402

PROTOCOL = "vla-diag-v2-pi05-replay-parity-debug-v1"
EXPERIMENT = "codex-065-v2-pi05-replay-parity-debug"
SEALED_OBJECT_TASKS = {7, 8, 9}
DEFAULT_VARIANTS = (
    "clean:vd2_ddc90a79a7d45ebb6885",  # replay-passed libero_object
    "vd2_0e0370e4301f50356927",        # replay-failed libero_goal motion_blur
    "vd2_dbcc562bb242c08b955b",        # replay-failed libero_10 motion_blur
)


class ParityError(ValueError):
    pass


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise ParityError(message)


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(value: Any) -> str:
    raw = value if isinstance(value, bytes) else _canonical(value)
    return hashlib.sha256(raw).hexdigest()


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    _need(isinstance(value, dict), f"{path} must contain an object")
    return value


def _read_jsonl(path: Path) -> tuple[list[dict[str, Any]], bytes]:
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    _need(all(isinstance(row, dict) for row in rows), f"{path} contains a non-object row")
    return rows, raw


def _read_trace(path: Path) -> list[dict[str, Any]]:
    rows, _ = _read_jsonl(path)
    _need(bool(rows), f"empty trace: {path}")
    for index, row in enumerate(rows):
        _need(type(row.get("step")) is int and row["step"] == index,
              f"trace steps are not contiguous at {path}:{index}")
        action = np.asarray(row.get("action"), dtype=np.float32).reshape(-1)
        _need(action.shape == (7,) and np.isfinite(action).all(),
              f"invalid action at {path}:{index}")
    return rows


def _state_arrays(env: Any) -> dict[str, np.ndarray]:
    data = getattr(getattr(env, "sim", None), "data", None)
    _need(data is not None, "environment has no simulator data")
    result: dict[str, np.ndarray] = {}
    for name in ("qpos", "qvel", "ctrl", "act"):
        value = getattr(data, name, None)
        if value is not None:
            result[name] = np.ascontiguousarray(np.asarray(value).copy())
    _need(bool(result), "simulator exposes no comparable state fields")
    return result


def _state_summary(values: Mapping[str, np.ndarray]) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    for name, value in values.items():
        fields[name] = {
            "dtype": str(value.dtype),
            "shape": list(value.shape),
            "sha256": hashlib.sha256(value.tobytes()).hexdigest(),
        }
    return {"fields": fields, "sha256": digest(fields)}


def _obs_summary(obs: Any) -> dict[str, Any]:
    if isinstance(obs, (tuple, list)) and obs and isinstance(obs[0], Mapping):
        obs = obs[0]
    if not isinstance(obs, Mapping):
        return {"kind": type(obs).__name__}
    fields: dict[str, Any] = {}
    for key in sorted(obs):
        value = obs[key]
        if isinstance(value, np.ndarray):
            array = np.ascontiguousarray(value)
            fields[str(key)] = {
                "dtype": str(array.dtype),
                "shape": list(array.shape),
                "sha256": hashlib.sha256(array.tobytes()).hexdigest(),
            }
        elif isinstance(value, (str, int, float, bool)) or value is None:
            fields[str(key)] = value
        else:
            fields[str(key)] = type(value).__name__
    return {"fields": fields, "sha256": digest(fields)}


def _step(env: Any, action: np.ndarray) -> tuple[Any, bool]:
    output = env.step(action)
    if isinstance(output, tuple):
        obs = output[0]
        terminated = len(output) >= 3 and bool(output[2])
    else:
        obs, terminated = output, False
    return obs, terminated


def _settle(env: Any, entry: Mapping[str, Any], init_states: Any) -> dict[str, Any]:
    env.reset(multimodal_episode_index=int(entry["episode"]))
    wait_action = np.array([0, 0, 0, 0, 0, 0, -1], dtype=np.float32)
    if hasattr(env, "set_wait_phase"):
        env.set_wait_phase(True)
    try:
        obs = env.set_init_state(init_states[int(entry["init_state_id"])])
        for _ in range(10):
            obs, terminated = _step(env, wait_action)
            _need(not terminated, "environment terminated during settling")
    finally:
        if hasattr(env, "set_wait_phase"):
            env.set_wait_phase(False)
    if hasattr(env, "on_wait_complete"):
        obs = env.on_wait_complete(obs)
    state = _state_arrays(env)
    return {"state": state, "state_summary": _state_summary(state), "obs": _obs_summary(obs)}


def _seed_policy_runtime_for_replay(entry: Mapping[str, Any], policy_name: str) -> int:
    # execute_policy_episode seeds Python/NumPy/Torch immediately before reset.
    # Reproduce that boundary even though this diagnostic replays fixed actions.
    from evaluate_vla import _seed_policy_runtime, paired_policy_seed
    seed = paired_policy_seed(entry, policy_name)
    _seed_policy_runtime(object(), seed)
    return int(seed)


def _replay(env: Any, entry: Mapping[str, Any], trace: Sequence[Mapping[str, Any]],
            init_states: Any, *, policy_name: str) -> dict[str, Any]:
    policy_seed = _seed_policy_runtime_for_replay(entry, policy_name)
    settled = _settle(env, entry, init_states)
    steps: list[dict[str, Any]] = []
    terminated = False
    for index, item in enumerate(trace):
        action = np.asarray(item["action"], dtype=np.float32).reshape(-1)
        obs, terminated = _step(env, action)
        state = _state_arrays(env)
        steps.append({
            "step": index,
            "state": state,
            "state_summary": _state_summary(state),
            "obs": _obs_summary(obs),
            "terminated": bool(terminated),
        })
        if terminated:
            break
    terminal = _state_arrays(env)
    return {
        "settled": settled,
        "steps": steps,
        "terminal": {"state": terminal, "state_summary": _state_summary(terminal)},
        "success": bool(env.check_success()),
        "replayed_steps": len(steps),
    }


def _compare_arrays(left: Mapping[str, np.ndarray], right: Mapping[str, np.ndarray]) -> dict[str, Any]:
    fields = sorted(set(left) | set(right))
    out: dict[str, Any] = {"exact": True, "fields": {}}
    for name in fields:
        if name not in left or name not in right:
            out["exact"] = False
            out["fields"][name] = {"present_in_both": False}
            continue
        a, b = left[name], right[name]
        same_shape = a.shape == b.shape
        same = same_shape and np.array_equal(a, b)
        record: dict[str, Any] = {
            "present_in_both": True,
            "shape_left": list(a.shape),
            "shape_right": list(b.shape),
            "exact": bool(same),
        }
        if same_shape and a.size:
            delta = np.abs(a.astype(np.float64) - b.astype(np.float64))
            record["max_abs_delta"] = float(np.max(delta))
            record["nonzero_delta_count"] = int(np.count_nonzero(delta))
            if not same:
                record["first_mismatch_index"] = [int(index) for index in np.argwhere(delta != 0)[0]]
        out["fields"][name] = record
        out["exact"] = bool(out["exact"] and same)
    return out


def _compare_runs(left: Mapping[str, Any], right: Mapping[str, Any]) -> dict[str, Any]:
    settle = _compare_arrays(left["settled"]["state"], right["settled"]["state"])
    obs_settle_exact = left["settled"]["obs"] == right["settled"]["obs"]
    step_count = min(len(left["steps"]), len(right["steps"]))
    step_records: list[dict[str, Any]] = []
    first_state_divergence: dict[str, Any] | None = None
    first_observation_divergence: dict[str, Any] | None = None
    for index in range(step_count):
        state = _compare_arrays(left["steps"][index]["state"], right["steps"][index]["state"])
        obs_exact = left["steps"][index]["obs"] == right["steps"][index]["obs"]
        record = {"step": index, "state": state, "obs_exact": obs_exact}
        step_records.append(record)
        if first_state_divergence is None and not state["exact"]:
            first_state_divergence = record
        if first_observation_divergence is None and not obs_exact:
            first_observation_divergence = record
    length_divergence = None
    if len(left["steps"]) != len(right["steps"]):
        length_divergence = {
            "step": step_count,
            "reason": "different_replay_length",
            "left_steps": len(left["steps"]),
            "right_steps": len(right["steps"]),
        }
    first_divergence = first_state_divergence or first_observation_divergence or length_divergence
    terminal = _compare_arrays(left["terminal"]["state"], right["terminal"]["state"])
    return {
        "settle_state_exact": bool(settle["exact"]),
        "settle_obs_exact": bool(obs_settle_exact),
        "step_count_left": len(left["steps"]),
        "step_count_right": len(right["steps"]),
        "step_state_exact": all(bool(item["state"]["exact"]) for item in step_records)
        and len(left["steps"]) == len(right["steps"]),
        "terminal_state_exact": bool(terminal["exact"]),
        "success_exact": bool(left["success"] == right["success"]),
        "left_success": bool(left["success"]),
        "right_success": bool(right["success"]),
        "first_divergence": first_divergence,
        "first_state_divergence": first_state_divergence,
        "first_observation_divergence": first_observation_divergence,
        "terminal_compare": terminal,
        "step_records": step_records,
    }


def _make_env(*, mode: str, entry: Mapping[str, Any], condition: str,
              schedule_entries: Sequence[Mapping[str, Any]], libero_root: Path,
              run_seed: int, render_gpu_device_id: int) -> Any:
    # Keep simulator-heavy imports lazy so contract/unit tests run without robosuite.
    from libero.libero.envs.env_wrapper import ControlEnv, OffScreenRenderEnv
    from libero.libero.envs.multimodal_perturbations import PerturbationSchedule
    bddl_path = libero_root / "bddl_files" / str(entry["bddl_file"])
    _need(bddl_path.exists(), f"missing BDDL: {bddl_path}")
    kwargs: dict[str, Any] = {
        "bddl_file_name": str(bddl_path),
        "hard_reset": False,
        "multimodal_seed": int(run_seed),
        "benchmark_distractor_pool": int(required_distractor_pool(entry, condition=condition)),
    }
    if condition == "perturbed":
        kwargs["multimodal_schedule"] = PerturbationSchedule(list(schedule_entries), seed=int(run_seed))
    if mode == "offscreen":
        kwargs.update({
            "camera_heights": 256,
            "camera_widths": 256,
            "use_camera_obs": True,
            "render_gpu_device_id": int(render_gpu_device_id),
        })
        env = OffScreenRenderEnv(**kwargs)
    elif mode == "control":
        kwargs.update({
            "camera_heights": 1,
            "camera_widths": 1,
            "use_camera_obs": False,
            "has_offscreen_renderer": False,
            "render_gpu_device_id": -1,
        })
        env = ControlEnv(**kwargs)
    else:
        raise ParityError(f"unknown environment mode: {mode}")
    env.seed(int(run_seed))
    return env


def _group_key(row: Mapping[str, Any], entry: Mapping[str, Any]) -> tuple[Any, ...]:
    condition = str(row["condition"])
    return (
        condition,
        str(entry["bddl_file"]),
        str(entry["init_states_file"]),
        int(required_distractor_pool(entry, condition=condition)),
    )


def run_debug(*, results_path: Path, trace_root: Path, manifest_path: Path,
              source_manifest_path: Path, libero_root: Path, output_path: Path,
              variants: Sequence[str], render_gpu_device_id: int,
              policy_name: str) -> dict[str, Any]:
    subset = _read_json(manifest_path)
    source = _read_json(source_manifest_path)
    source_entries = {str(item["variant_id"]): item for item in source.get("entries", [])}
    _need(source_entries, "source manifest has no entries")
    rows, results_raw = _read_jsonl(results_path)
    rows_by_key: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    selected: list[dict[str, Any]] = []
    for row in rows:
        variant = str(row.get("variant_id"))
        paired = str(row.get("paired_variant_id", variant))
        entry = source_entries.get(paired)
        _need(entry is not None, f"missing source entry for {paired}")
        _need(not (str(entry.get("suite")) == "libero_object" and int(entry.get("task_id", -1)) in SEALED_OBJECT_TASKS),
              "sealed libero_object task selected")
        key = _group_key(row, entry)
        rows_by_key.setdefault(key, []).append(row)
        if variant in variants:
            selected.append(row)
    _need(selected, "none of the requested variants are in results")

    # Validate subset/source provenance before running any environment.
    if subset.get("source_manifest", {}).get("path"):
        expected = str(subset["source_manifest"].get("sha256", ""))
        actual = hashlib.sha256(source_manifest_path.read_bytes()).hexdigest()
        _need(not expected or expected == actual, "source manifest SHA-256 mismatch")

    selected_keys = {_group_key(row, source_entries[str(row.get("paired_variant_id", row["variant_id"]))]) for row in selected}
    reports: list[dict[str, Any]] = []
    for key in sorted(selected_keys, key=str):
        group_rows = rows_by_key[key]
        condition, _bddl, init_name, _pool = key
        schedule_entries = [source_entries[str(r.get("paired_variant_id", r["variant_id"]))] for r in group_rows]
        first_entry = schedule_entries[0]
        init_path = libero_root / "init_files" / init_name
        _need(init_path.exists(), f"missing init file: {init_path}")
        init_states = _load_states(init_path)
        control = offscreen = None
        try:
            os.environ.setdefault("MUJOCO_GL", "egl")
            control = _make_env(mode="control", entry=first_entry, condition=condition,
                                schedule_entries=schedule_entries, libero_root=libero_root,
                                run_seed=int(source.get("seed", source.get("benchmark", {}).get("seed", 0))),
                                render_gpu_device_id=render_gpu_device_id)
            offscreen = _make_env(mode="offscreen", entry=first_entry, condition=condition,
                                  schedule_entries=schedule_entries, libero_root=libero_root,
                                  run_seed=int(source.get("seed", source.get("benchmark", {}).get("seed", 0))),
                                  render_gpu_device_id=render_gpu_device_id)
            for row in group_rows:
                variant = str(row.get("variant_id"))
                if variant not in variants:
                    continue
                paired = str(row.get("paired_variant_id", variant))
                entry = source_entries[paired]
                safe_variant = "".join(ch if ch.isalnum() or ch in "_.-" else "_" for ch in variant).strip("._")
                trace = _read_trace(trace_root / safe_variant / "trace.jsonl")
                left = _replay(control, entry, trace, init_states, policy_name=policy_name)
                right = _replay(offscreen, entry, trace, init_states, policy_name=policy_name)
                comparison = _compare_runs(left, right)
                reports.append({
                    "variant_id": variant,
                    "paired_variant_id": paired,
                    "suite": row.get("suite"),
                    "task_id": row.get("task_id"),
                    "condition": row.get("condition"),
                    "trace_steps": len(trace),
                    "comparison": comparison,
                    "control": {
                        "success": left["success"],
                        "replayed_steps": left["replayed_steps"],
                        "settled_state_summary": left["settled"]["state_summary"],
                        "terminal_state_summary": left["terminal"]["state_summary"],
                    },
                    "offscreen": {
                        "success": right["success"],
                        "replayed_steps": right["replayed_steps"],
                        "settled_state_summary": right["settled"]["state_summary"],
                        "terminal_state_summary": right["terminal"]["state_summary"],
                    },
                    "recorded_terminal_match": {
                        "control": left["terminal"]["state_summary"] == row.get("terminal_state"),
                        "offscreen": right["terminal"]["state_summary"] == row.get("terminal_state"),
                    },
                })
        finally:
            if offscreen is not None:
                offscreen.close()
            if control is not None:
                control.close()

    mismatches = sum(not bool(item["comparison"]["terminal_state_exact"] and item["comparison"]["success_exact"])
                     for item in reports)
    receipt: dict[str, Any] = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "status": "passed" if mismatches == 0 else "failed",
        "score_boundary": {
            "physical_trials": 0,
            "model_scores": 0,
            "official_score_imported": False,
            "native_vla_leaderboard": False,
        },
        "sealed_holdout_touched": False,
        "inputs": {
            "policy_name": policy_name,
            "results_sha256": hashlib.sha256(results_raw).hexdigest(),
            "subset": str(manifest_path),
            "source_manifest": str(source_manifest_path),
            "trace_root": str(trace_root),
            "libero_root": str(libero_root),
            "variants": list(variants),
            "render_gpu_device_id": int(render_gpu_device_id),
        },
        "rows": reports,
        "replayed": len(reports),
        "mismatch_count": mismatches,
        "terminal_state_exact": all(bool(r["comparison"]["terminal_state_exact"]) for r in reports),
        "success_exact": all(bool(r["comparison"]["success_exact"]) for r in reports),
    }
    body = dict(receipt)
    receipt["receipt_sha256"] = digest(body)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(receipt, indent=2, sort_keys=True, default=_json_default) + "\n", encoding="utf-8")
    return receipt


def _json_default(value: Any) -> Any:
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(f"not JSON serializable: {type(value).__name__}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--trace-root", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--source-manifest", type=Path, required=True)
    parser.add_argument("--libero-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--variant", action="append", dest="variants", default=None)
    parser.add_argument("--render-gpu-device-id", type=int, default=0)
    parser.add_argument("--policy-name", default="pi05-codex061-real-jax")
    args = parser.parse_args(argv)
    variants = tuple(args.variants or DEFAULT_VARIANTS)
    try:
        receipt = run_debug(results_path=args.results, trace_root=args.trace_root,
                            manifest_path=args.manifest, source_manifest_path=args.source_manifest,
                            libero_root=args.libero_root, output_path=args.out,
                            variants=variants, render_gpu_device_id=args.render_gpu_device_id,
                            policy_name=args.policy_name)
    except Exception as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps({
        "status": receipt["status"],
        "replayed": receipt["replayed"],
        "mismatch_count": receipt["mismatch_count"],
        "terminal_state_exact": receipt["terminal_state_exact"],
        "success_exact": receipt["success_exact"],
        "out": str(args.out),
    }, indent=2))
    return 0 if receipt["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
