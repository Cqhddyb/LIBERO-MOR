"""CPU-only replay of recorded VLA-Diag v2 actions.

The script never loads a policy. It reconstructs the exact LIBERO task variant,
replays the recorded actions, and compares the terminal simulator digest and
host success checker against the GPU receipt.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
from pathlib import Path
import re
import sys
import tempfile
from typing import Any, Mapping

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from execute_benchmark import _load_states, manifest_api, required_distractor_pool  # noqa: E402


def encode(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(value: bytes | Any) -> str:
    raw = value if isinstance(value, bytes) else encode(value)
    return hashlib.sha256(raw).hexdigest()


def _normalized_text_bytes(raw: bytes) -> bytes:
    """Make text-artifact hashes independent of checkout line endings."""
    return raw.replace(b"\r\n", b"\n")


def _install_cpu_no_render_overlay() -> str | None:
    """Disable robosuite's eager GPU renderer without editing its checkout.

    Some LIBERO/robosuite distributions set ``MUJOCO_GPU_RENDERING=True`` in
    ``macros_private.py``.  That setting forces an EGL import even when this
    replay has no image consumer and ``MUJOCO_GL=disable`` is requested.  The
    overlay keeps the vendor package intact, overrides only the macro before
    robosuite's package initializer runs, and extends the package path back to
    the original checkout.  This is a CPU/no-render import shim, not a physics
    or action modification.
    """
    if "robosuite" in sys.modules:
        # The caller has already imported the package; changing its macro now
        # would be too late because binding_utils may already have imported EGL.
        return None
    os.environ["MUJOCO_GL"] = "disable"
    os.environ.pop("PYOPENGL_PLATFORM", None)
    package: Path | None = None
    for item in sys.path:
        root = Path(item or ".")
        candidate = root / "robosuite"
        if (candidate / "__init__.py").is_file() and (candidate / "macros.py").is_file():
            package = candidate.resolve()
            break
    if package is None:
        return None
    overlay_root = Path(tempfile.mkdtemp(prefix="vla_diag_robosuite_overlay_"))
    overlay = overlay_root / "robosuite"
    overlay.mkdir()
    init_text = (package / "__init__.py").read_text(encoding="utf-8")
    (overlay / "__init__.py").write_text(
        f"# VLA-Diag CPU/no-render overlay\n__path__.append({str(package)!r})\n"
        + init_text,
        encoding="utf-8",
    )
    macros_text = (package / "macros.py").read_text(encoding="utf-8")
    macros_text = macros_text.replace("MUJOCO_GPU_RENDERING = True", "MUJOCO_GPU_RENDERING = False")
    (overlay / "macros.py").write_text(macros_text, encoding="utf-8")
    # The vendor private macro file mirrors macros.py in the evaluation image;
    # only the renderer switch matters for this import boundary.
    (overlay / "macros_private.py").write_text(
        "MUJOCO_GPU_RENDERING = False\n", encoding="utf-8"
    )
    sys.path.insert(0, str(overlay_root))
    return str(overlay_root)


def terminal_state_receipt(env: Any) -> dict[str, Any]:
    data = getattr(getattr(env, "sim", None), "data", None)
    if data is None:
        raise RuntimeError("environment does not expose simulator data")
    fields: dict[str, Any] = {}
    for name in ("qpos", "qvel", "ctrl", "act"):
        value = getattr(data, name, None)
        if value is None:
            continue
        array = np.ascontiguousarray(np.asarray(value))
        fields[name] = {
            "dtype": str(array.dtype),
            "shape": list(array.shape),
            "sha256": hashlib.sha256(array.tobytes()).hexdigest(),
        }
    if not fields:
        raise RuntimeError("simulator data has no terminal state fields")
    return {"fields": fields, "sha256": digest(fields)}


def _read_jsonl(path: Path) -> tuple[list[dict[str, Any]], bytes]:
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    return rows, raw


def _load_trace(path: Path) -> tuple[list[dict[str, Any]], bytes]:
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    if not rows:
        raise ValueError(f"empty trace: {path}")
    for row in rows:
        if type(row) is not dict or type(row.get("action")) is not list:
            raise ValueError(f"invalid action trace row: {path}")
    return rows, raw


def _policy_runtime_seed(row: Mapping[str, Any]) -> int | None:
    """Mirror evaluate_vla._seed_policy_runtime for a recorded episode.

    The production rollout seeds Python/NumPy/(loaded) Torch immediately before
    env.reset.  Replaying the same actions without restoring that boundary can
    change simulator initialization on tasks whose contacts are numerically
    sensitive, even though the action trace is identical.
    """
    policy_name = row.get("policy_name")
    required = (policy_name, row.get("suite"), row.get("task_id"),
                row.get("seed_index"), row.get("init_state_id"))
    if any(value is None for value in required):
        return None
    token = "|".join((
        "mrb-policy-seed-v1",
        str(policy_name),
        str(row["suite"]),
        str(int(row["task_id"])),
        str(int(row["seed_index"])),
        str(int(row["init_state_id"])),
    ))
    seed = int.from_bytes(hashlib.sha256(token.encode("utf-8")).digest()[:4], "big")
    random.seed(seed)
    np.random.seed(seed)
    torch = sys.modules.get("torch")
    if torch is not None:
        try:
            torch.manual_seed(seed)
            if hasattr(torch, "cuda") and torch.cuda.is_available():
                torch.cuda.manual_seed_all(seed)
        except Exception:
            # CPU replay must not fail merely because an optional torch runtime
            # is partially initialized; Python/NumPy seeding is authoritative.
            pass
    return seed


def _step_env(env: Any, action: np.ndarray) -> tuple[Any, bool]:
    output = env.step(action)
    if isinstance(output, tuple):
        obs = output[0]
        terminated = len(output) >= 3 and bool(output[2])
    else:
        obs = output
        terminated = False
    return obs, terminated


def replay_row(*, row: dict[str, Any], entry: dict[str, Any], trace: list[dict[str, Any]],
               env: Any, libero_root: Path) -> dict[str, Any]:
    """Replay one row on the already grouped environment instance.

    The production evaluator reuses one environment per task/condition group.
    Reusing it here is part of the replay contract: MuJoCo reset state includes
    controller-side state that is not present in a pruned init-state file.
    """
    condition = str(row["condition"])
    init_path = libero_root / "init_files" / str(entry["init_states_file"])
    init_states = _load_states(init_path)
    policy_seed = _policy_runtime_seed(row)
    env.reset(multimodal_episode_index=int(entry["episode"]))
    if condition == "perturbed":
        active = env.get_task_variant()
        if str(active.get("variant_id")) != str(entry["variant_id"]):
            raise ValueError("perturbation variant mismatch during CPU replay")
    wait_steps = 10
    if hasattr(env, "set_wait_phase"):
        env.set_wait_phase(True)
    try:
        obs = env.set_init_state(init_states[int(entry["init_state_id"])])
        for _ in range(wait_steps):
            obs, terminated = _step_env(env, np.array([0, 0, 0, 0, 0, 0, -1], dtype=np.float32))
            if terminated:
                raise RuntimeError("environment terminated during replay settling")
    finally:
        if hasattr(env, "set_wait_phase"):
            env.set_wait_phase(False)
    if hasattr(env, "on_wait_complete"):
        obs = env.on_wait_complete(obs)

    replay_steps = 0
    terminated = False
    for item in trace:
        if int(item["step"]) != replay_steps:
            raise ValueError("trace step numbering is not contiguous")
        action = np.asarray(item["action"], dtype=np.float32).reshape(-1)
        if action.shape != (7,) or not np.isfinite(action).all():
            raise ValueError("invalid recorded action")
        obs, terminated = _step_env(env, action)
        replay_steps += 1
        if terminated:
            break
    replay_success = bool(env.check_success())
    terminal = terminal_state_receipt(env)
    expected_terminal = row.get("terminal_state")
    terminal_match = terminal == expected_terminal
    success_match = replay_success == bool(row["success"])
    length_match = replay_steps == int(row["episode_length"])
    return {
        "variant_id": row["variant_id"],
        "policy_runtime_seed": policy_seed,
        "condition": condition,
        "trace_steps": len(trace),
        "replayed_steps": replay_steps,
        "length_match": length_match,
        "replay_success": replay_success,
        "recorded_success": bool(row["success"]),
        "success_match": success_match,
        "terminal_state": terminal,
        "recorded_terminal_state": expected_terminal,
        "terminal_state_match": terminal_match,
        "mismatch": not (length_match and success_match and terminal_match),
    }


def _is_paired_subset_schema(schema_version: str) -> bool:
    """Return whether a manifest is a versioned paired-pilot subset.

    The subset is only a selector; the full manifest is still loaded and
    checked by SHA below.  Keeping this predicate separate makes schema
    upgrades testable without constructing a simulator.
    """
    return bool(re.fullmatch(
        r"(?:vla-diag-v2-paired-pilot-subset|vla-diag-v2-full-process-paired-subset)-v[0-9]+",
        str(schema_version),
    ))


def _make_replay_env(*, entry: dict[str, Any], condition: str,
                     schedule_entries: list[dict[str, Any]], libero_root: Path,
                     run_seed: int) -> Any:
    _install_cpu_no_render_overlay()
    from libero.libero.envs.env_wrapper import ControlEnv
    from libero.libero.envs.multimodal_perturbations import PerturbationSchedule

    bddl_path = libero_root / "bddl_files" / str(entry["bddl_file"])
    env_kwargs: dict[str, Any] = {
        "bddl_file_name": str(bddl_path),
        "camera_heights": 1,
        "camera_widths": 1,
        "use_camera_obs": False,
        "has_offscreen_renderer": False,
        "render_gpu_device_id": -1,
        "hard_reset": False,
        "multimodal_seed": run_seed,
        "benchmark_distractor_pool": required_distractor_pool(entry, condition=condition),
    }
    if condition == "perturbed":
        env_kwargs["multimodal_schedule"] = PerturbationSchedule(schedule_entries, seed=run_seed)
    env = ControlEnv(**env_kwargs)
    env.seed(run_seed)
    return env

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--trace-root", type=Path, required=True)
    parser.add_argument("--libero-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--source-manifest",
        type=Path,
        help=(
            "full vla-diag manifest when --manifest is a paired-pilot subset; "
            "otherwise the subset's source_manifest.path is resolved from the repo root"
        ),
    )
    args = parser.parse_args()

    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    manifest_raw = _normalized_text_bytes(args.manifest.read_bytes())
    manifest = json.loads(manifest_raw)
    source_manifest_raw: bytes | None = None
    # Paired-pilot subsets are intentionally versioned independently from the
    # full v2 manifest. Accept newer subset revisions (for example v2) only
    # through the same source-manifest + SHA gate; never infer entries from the
    # subset itself or silently fall back to a mutable full manifest.
    schema_version = str(manifest.get("schema_version", ""))
    if _is_paired_subset_schema(schema_version):
        source_info = manifest.get("source_manifest")
        if not isinstance(source_info, dict) or not source_info.get("path"):
            raise ValueError("paired-pilot subset lacks source_manifest.path")
        source_path = args.source_manifest
        if source_path is None:
            source_path = ROOT / str(source_info["path"])
        source_path = source_path.resolve()
        source_manifest_raw = _normalized_text_bytes(source_path.read_bytes())
        expected_source_sha = str(source_info.get("sha256", ""))
        actual_source_sha = digest(source_manifest_raw)
        if expected_source_sha and actual_source_sha != expected_source_sha:
            raise ValueError(
                "source manifest sha256 mismatch: "
                f"expected {expected_source_sha}, got {actual_source_sha}"
            )
        source_manifest = json.loads(source_manifest_raw)
        manifest_api.validate_manifest(source_manifest, libero_root=args.libero_root.resolve())
        entries = {str(item["variant_id"]): item for item in source_manifest["entries"]}
        replay_seed = int(source_manifest.get("seed", source_manifest["benchmark"].get("seed", 0)))
    else:
        manifest_api.validate_manifest(manifest, libero_root=args.libero_root.resolve())
        entries = {str(item["variant_id"]): item for item in manifest["entries"]}
        replay_seed = int(manifest.get("seed", manifest["benchmark"].get("seed", 0)))
    rows, results_raw = _read_jsonl(args.results)
    if not rows:
        raise ValueError("no result rows")
    if any(not bool(row.get("execution_valid")) for row in rows):
        raise ValueError("CPU replay requires all input rows to be execution_valid")

    prepared: list[dict[str, Any]] = []
    for row in rows:
        paired = str(row.get("paired_variant_id", row["variant_id"]))
        entry = entries.get(paired)
        if entry is None:
            raise ValueError(f"variant missing from manifest: {paired}")
        safe_variant = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(row["variant_id"])).strip("._")
        trace_path = args.trace_root / safe_variant / "trace.jsonl"
        trace, trace_raw = _load_trace(trace_path)
        prepared.append({"row": row, "entry": entry, "trace": trace, "trace_sha256": digest(trace_raw)})

    # Mirror evaluate_vla.py's one-env-per-task/condition grouping.  A fresh
    # environment per row is not equivalent because pruned init states omit
    # controller-side reset state (ctrl/act), which is carried by the grouped
    # MuJoCo instance in the production run.
    groups: dict[tuple[str, str, str, int], list[dict[str, Any]]] = {}
    group_order: list[tuple[str, str, str, int]] = []
    for item in prepared:
        condition = str(item["row"]["condition"])
        entry = item["entry"]
        key = (
            condition,
            str(entry["bddl_file"]),
            str(entry["init_states_file"]),
            int(required_distractor_pool(entry, condition=condition)),
        )
        if key not in groups:
            groups[key] = []
            group_order.append(key)
        groups[key].append(item)

    report_by_index: dict[int, dict[str, Any]] = {}
    for key in group_order:
        condition, _bddl, _init, _pool = key
        group = groups[key]
        schedule_entries = [item["entry"] for item in group] if condition == "perturbed" else []
        env = _make_replay_env(
            entry=group[0]["entry"], condition=condition,
            schedule_entries=schedule_entries,
            libero_root=args.libero_root.resolve(), run_seed=replay_seed,
        )
        try:
            for item in group:
                report = replay_row(
                    row=item["row"], entry=item["entry"], trace=item["trace"],
                    env=env, libero_root=args.libero_root.resolve(),
                )
                report["trace_sha256"] = item["trace_sha256"]
                report_by_index[prepared.index(item)] = report
        finally:
            env.close()
    reports = [report_by_index[index] for index in range(len(prepared))]

    mismatches = sum(bool(item["mismatch"]) for item in reports)
    receipt = {
        "protocol": "vla-diag-v2-cpu-replay-v1",
        "manifest_sha256": digest(manifest_raw),
        "source_manifest_sha256": digest(source_manifest_raw) if source_manifest_raw is not None else None,
        "results_sha256": digest(results_raw),
        "rows": reports,
        "replayed": len(reports),
        "mismatch_count": mismatches,
        "terminal_state_exact": all(item["terminal_state_match"] for item in reports),
        "success_exact": all(item["success_match"] for item in reports),
    }
    receipt["receipt_sha256"] = digest(receipt)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(json.dumps(receipt, indent=2, sort_keys=True) .encode() + b"\n")
    print(json.dumps({
        "status": "passed" if mismatches == 0 else "failed",
        "replayed": len(reports),
        "mismatch_count": mismatches,
        "terminal_state_exact": receipt["terminal_state_exact"],
        "success_exact": receipt["success_exact"],
        "out": str(args.out),
    }, indent=2))
    return 0 if mismatches == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

