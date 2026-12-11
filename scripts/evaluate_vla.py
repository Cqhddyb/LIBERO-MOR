#!/usr/bin/env python3
"""Evaluate a VLA policy on paired clean and perturbed manifest episodes.

This is a bounded evaluation interface. It consumes the existing benchmark
manifest without changing it and writes one JSON object per executed episode.
Use ``scripts/run_headless.py`` when launching on a server without a display.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
import time
import traceback
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
SCRIPTS_ROOT = ROOT / "scripts"
if str(SCRIPTS_ROOT) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_ROOT))

from execute_benchmark import (  # noqa: E402
    DEFAULT_LIBERO_ROOT,
    DEFAULT_MODALITIES,
    SMALL_SCALE_SAFETY_LIMIT,
    TASK_MAX_STEPS,
    _csv_values,
    _load_states,
    _variant_contract_errors,
    manifest_api,
    select_entries,
)
from libero.libero.benchmark.vla_policy import PolicyPredictionFailure  # noqa: E402


REQUIRED_RESULT_FIELDS = (
    "variant_id",
    "policy_name",
    "success",
    "episode_length",
    "runtime",
)


def extract_robot_state(observation: Mapping[str, Any]) -> dict[str, np.ndarray]:
    """Return policy-visible numeric non-image observations."""

    state: dict[str, np.ndarray] = {}
    for key, value in observation.items():
        if not isinstance(value, np.ndarray) or not np.issubdtype(value.dtype, np.number):
            continue
        if value.ndim == 3 and value.shape[-1] >= 3 and (key.endswith("_image") or key == "render"):
            continue
        state[str(key)] = value
    return state


def validate_action(action: Any) -> np.ndarray:
    """Validate the policy/environment action boundary without hiding errors."""

    if hasattr(action, "detach"):
        action = action.detach().cpu().numpy()
    value = np.asarray(action, dtype=np.float32).reshape(-1)
    if value.shape != (7,) or not np.all(np.isfinite(value)):
        raise ValueError(f"policy returned invalid action shape/values: {value.shape}")
    return value


def pairing_key(entry: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "suite": str(entry["suite"]),
        "task_id": int(entry["task_id"]),
        "seed_index": int(entry["seed_index"]),
        "init_state_id": int(entry["init_state_id"]),
    }


def paired_policy_seed(entry: Mapping[str, Any], policy_name: str) -> int:
    """Return a policy RNG seed shared by every condition in one paired cell."""

    key = pairing_key(entry)
    token = "|".join((
        "mrb-policy-seed-v1",
        str(policy_name),
        key["suite"],
        str(key["task_id"]),
        str(key["seed_index"]),
        str(key["init_state_id"]),
    ))
    return int.from_bytes(hashlib.sha256(token.encode("utf-8")).digest()[:4], "big")


def _seed_policy_runtime(policy: Any, seed: int) -> None:
    """Seed common stochastic policy runtimes without importing new frameworks."""

    random.seed(seed)
    np.random.seed(seed)
    torch = sys.modules.get("torch")
    if torch is not None:
        torch.manual_seed(seed)
        if hasattr(torch, "cuda") and torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)
    set_seed = getattr(policy, "set_seed", None)
    if callable(set_seed):
        set_seed(seed)


def _result_base(
    entry: Mapping[str, Any],
    *,
    policy_name: str,
    condition: str,
    manifest_sha256: str,
) -> dict[str, Any]:
    original_variant_id = str(entry["variant_id"])
    variant_id = original_variant_id if condition == "perturbed" else f"clean:{original_variant_id}"
    return {
        "variant_id": variant_id,
        "policy_name": str(policy_name),
        "success": False,
        "episode_length": 0,
        "runtime": 0.0,
        "condition": condition,
        "paired_variant_id": original_variant_id,
        "pairing_key": pairing_key(entry),
        "suite": entry.get("suite"),
        "task_id": int(entry.get("task_id", -1)),
        "task_name": entry.get("task_name"),
        "seed": int(entry.get("seed", 0)),
        "seed_index": int(entry.get("seed_index", -1)),
        "init_state_id": int(entry.get("init_state_id", -1)),
        "perturbation": None if condition == "clean" else entry.get("perturbation"),
        "execution_valid": False,
        "success_checker": "env.check_success()",
        "success_checker_called": False,
        "manifest_sha256": manifest_sha256,
        "error": None,
    }


def execute_policy_episode(
    entry: Mapping[str, Any],
    *,
    env: Any,
    init_states: np.ndarray,
    policy: Any,
    policy_name: str,
    condition: str,
    max_steps: int,
    num_steps_wait: int,
    manifest_sha256: str,
    diagnostic_dir: Path | None = None,
    diagnostic_frame_interval: int = 10,
) -> dict[str, Any]:
    """Execute one clean or perturbed episode using the original checker."""

    if condition not in {"clean", "perturbed"}:
        raise ValueError("condition must be clean or perturbed")
    row = _result_base(
        entry,
        policy_name=policy_name,
        condition=condition,
        manifest_sha256=manifest_sha256,
    )
    started = time.perf_counter()
    checker_available = False
    success = False
    diagnostic_rows: list[dict[str, Any]] = []
    diagnostic_frames: list[tuple[int, str, np.ndarray]] = []
    try:
        init_state_id = int(entry["init_state_id"])
        if not 0 <= init_state_id < len(init_states):
            raise IndexError(
                f"init_state_id={init_state_id} outside saved state count {len(init_states)}"
            )
        policy_rng_seed = paired_policy_seed(entry, policy_name)
        _seed_policy_runtime(policy, policy_rng_seed)
        row["policy_seed"] = policy_rng_seed
        row["policy_seed_protocol"] = (
            "deterministic-openvla-eval-v1"
            if str(policy_name).lower().startswith("openvla")
            else "paired-key-sha256-v1"
        )
        policy.reset()
        obs = env.reset(multimodal_episode_index=int(entry["episode"]))
        checker_available = True
        if condition == "perturbed":
            active = env.get_task_variant()
            contract_errors = _variant_contract_errors(entry, active)
            if contract_errors:
                raise ValueError("; ".join(contract_errors))
            row["active_task_variant"] = active

        obs = env.set_init_state(init_states[init_state_id])
        terminated = False
        for _ in range(max(0, int(num_steps_wait))):
            wait_action = np.zeros(7, dtype=np.float32)
            wait_action[-1] = -1.0
            output = env.step(wait_action)
            if isinstance(output, tuple):
                obs = output[0]
                terminated = len(output) >= 3 and bool(output[2])
            else:
                obs = output
            if terminated:
                break

        while row["episode_length"] < int(max_steps) and not terminated:
            if not isinstance(obs, Mapping):
                raise TypeError(f"environment returned non-mapping observation {type(obs).__name__}")
            language = str(getattr(env, "language_instruction", ""))
            action = validate_action(policy.predict(obs, language, extract_robot_state(obs)))
            if diagnostic_dir is not None:
                trace = {
                    "step": int(row["episode_length"]),
                    "language_instruction": language,
                    "action": action.tolist(),
                }
                for key in (
                    "robot0_eef_pos",
                    "robot0_eef_quat",
                    "robot0_gripper_qpos",
                    "robot0_joint_pos",
                ):
                    value = obs.get(key)
                    if isinstance(value, np.ndarray):
                        trace[key] = value.tolist()
                backend = getattr(policy, "backend", None)
                if backend is None:
                    backend = getattr(policy, "adapter", None)
                model_diagnostics = getattr(backend, "last_diagnostics", None)
                if isinstance(model_diagnostics, Mapping):
                    trace["model"] = dict(model_diagnostics)
                diagnostic_rows.append(trace)
                interval = max(1, int(diagnostic_frame_interval))
                if row["episode_length"] % interval == 0:
                    for camera_key in ("agentview_image", "robot0_eye_in_hand_image"):
                        image = obs.get(camera_key)
                        if isinstance(image, np.ndarray) and image.ndim == 3:
                            diagnostic_frames.append(
                                (int(row["episode_length"]), camera_key, np.array(image, copy=True))
                            )
            output = env.step(action)
            row["episode_length"] += 1
            if isinstance(output, tuple):
                obs = output[0]
                terminated = len(output) >= 3 and bool(output[2])
            else:
                obs = output
            success = bool(env.check_success())
            row["success_checker_called"] = True
            if success:
                break

        if not row["success_checker_called"]:
            success = bool(env.check_success())
            row["success_checker_called"] = True
        row["success"] = success
        if condition == "perturbed":
            metadata = env.get_perturbation_metadata()
            row["multimodal"] = metadata
            level = str(entry.get("implementation_level", ""))
            if not bool(metadata.get("application", {}).get(level, False)):
                raise RuntimeError(
                    f"perturbation controller did not confirm application level {level!r}"
                )
        row["execution_valid"] = True
    except PolicyPredictionFailure as exc:
        # A model output outside its action protocol is a real robustness
        # failure, not an infrastructure failure.  Preserve it in the metric
        # denominator while retaining the exact failure for auditing.
        row["policy_failure"] = {"type": type(exc).__name__, "message": str(exc)}
        row["success"] = False
        if condition == "perturbed":
            try:
                metadata = env.get_perturbation_metadata()
                row["multimodal"] = metadata
                level = str(entry.get("implementation_level", ""))
                if not bool(metadata.get("application", {}).get(level, False)):
                    raise RuntimeError(
                        f"perturbation controller did not confirm application level {level!r}"
                    )
            except Exception as metadata_exc:
                row["error"] = {
                    "type": type(metadata_exc).__name__,
                    "message": str(metadata_exc),
                }
        row["execution_valid"] = row["error"] is None
    except Exception as exc:
        row["error"] = {"type": type(exc).__name__, "message": str(exc)}
        if diagnostic_dir is not None:
            row["error"]["traceback"] = traceback.format_exc()
    finally:
        if checker_available and not row["success_checker_called"]:
            try:
                row["success"] = bool(env.check_success())
                row["success_checker_called"] = True
            except Exception as exc:
                if row["error"] is None:
                    row["error"] = {"type": type(exc).__name__, "message": str(exc)}
        row["runtime"] = round(time.perf_counter() - started, 6)
        row["execution_valid"] = bool(
            row["execution_valid"]
            and row["success_checker_called"]
            and row["error"] is None
        )
        if diagnostic_dir is not None:
            safe_id = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(row["variant_id"])).strip("._")
            episode_dir = diagnostic_dir / (safe_id or "episode")
            episode_dir.mkdir(parents=True, exist_ok=True)
            trace_path = episode_dir / "trace.jsonl"
            trace_path.write_text(
                "".join(json.dumps(item, sort_keys=True) + "\n" for item in diagnostic_rows),
                encoding="utf-8",
            )
            if diagnostic_frames:
                import imageio.v3 as iio

                frames_dir = episode_dir / "frames"
                frames_dir.mkdir(parents=True, exist_ok=True)
                for step, camera_key, image in diagnostic_frames:
                    iio.imwrite(frames_dir / f"{step:04d}_{camera_key}.png", image)
            metadata = {
                "variant_id": row["variant_id"],
                "policy_name": policy_name,
                "condition": condition,
                "success": bool(row["success"]),
                "execution_valid": bool(row["execution_valid"]),
                "episode_length": int(row["episode_length"]),
                "trace_rows": len(diagnostic_rows),
                "saved_frames": len(diagnostic_frames),
            }
            (episode_dir / "metadata.json").write_text(
                json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8"
            )
            row["diagnostic_dir"] = str(episode_dir)
    return row


def _write_jsonl_row(stream: Any, row: Mapping[str, Any]) -> None:
    missing = [field for field in REQUIRED_RESULT_FIELDS if field not in row]
    if missing:
        raise ValueError(f"result is missing required fields: {missing}")
    stream.write(json.dumps(dict(row), default=_jsonable, sort_keys=True) + "\n")
    stream.flush()


def _jsonable(value: Any) -> Any:
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, (np.integer, np.floating)):
        return value.item()
    if isinstance(value, Path):
        return str(value)
    raise TypeError(f"cannot serialize {type(value).__name__}")


def _task_groups(entries: Sequence[Mapping[str, Any]]) -> dict[tuple[Any, ...], list[dict[str, Any]]]:
    groups: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    for raw in entries:
        entry = dict(raw)
        key = (
            entry["suite"],
            entry["task_id"],
            entry["task_name"],
            entry["bddl_file"],
            entry["init_states_file"],
        )
        groups.setdefault(key, []).append(entry)
    return groups


def _task_groups_by_condition(
    entries: Sequence[Mapping[str, Any]],
) -> dict[tuple[Any, ...], list[dict[str, Any]]]:
    groups: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    for raw in entries:
        entry = dict(raw)
        key = (
            entry.pop("_condition"),
            entry["suite"],
            entry["task_id"],
            entry["task_name"],
            entry["bddl_file"],
            entry["init_states_file"],
        )
        groups.setdefault(key, []).append(entry)
    return groups


def _pairing_tuple(entry: Mapping[str, Any]) -> tuple[str, int, int, int]:
    key = pairing_key(entry)
    return key["suite"], key["task_id"], key["seed_index"], key["init_state_id"]


def deduplicate_clean_entries(entries: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Select one deterministic manifest row for each reusable clean baseline."""

    representatives: dict[tuple[str, int, int, int], dict[str, Any]] = {}
    for raw in sorted(entries, key=lambda row: str(row["variant_id"])):
        entry = dict(raw)
        representatives.setdefault(_pairing_tuple(entry), entry)
    return [representatives[key] for key in sorted(representatives)]


def shard_entries(
    entries: Sequence[Mapping[str, Any]],
    *,
    num_shards: int,
    shard_index: int,
    clean: bool,
) -> list[dict[str, Any]]:
    """Partition execution units deterministically and without overlap."""

    if num_shards <= 0 or not 0 <= shard_index < num_shards:
        raise ValueError("--num-shards must be positive and --shard-index must be in range")
    key = _pairing_tuple if clean else lambda row: str(row["variant_id"])
    ordered = sorted((dict(row) for row in entries), key=key)
    return [row for index, row in enumerate(ordered) if index % num_shards == shard_index]


def _subset_entries(
    manifest: Mapping[str, Any],
    subset_path: str,
    manifest_sha256: str,
) -> list[dict[str, Any]]:
    if not subset_path:
        return [dict(row) for row in manifest["entries"]]
    subset = json.loads(Path(subset_path).resolve().read_text(encoding="utf-8"))
    expected_sha = str(subset.get("source_manifest", {}).get("sha256", ""))
    if expected_sha != manifest_sha256:
        raise ValueError(
            f"subset source manifest SHA-256 {expected_sha!r} does not match {manifest_sha256!r}"
        )
    variant_ids = list(subset.get("variant_ids", []))
    if not variant_ids or len(variant_ids) != len(set(variant_ids)):
        raise ValueError("subset variant_ids must be a non-empty unique list")
    by_id = {str(row["variant_id"]): dict(row) for row in manifest["entries"]}
    missing = [str(value) for value in variant_ids if str(value) not in by_id]
    if missing:
        raise ValueError(f"subset references {len(missing)} unknown variants; first={missing[0]!r}")
    return [by_id[str(value)] for value in variant_ids]


def _execution_key(row: Mapping[str, Any]) -> tuple[Any, ...]:
    condition = str(row.get("condition", ""))
    if condition == "clean":
        nested = row.get("pairing_key", {})
        return (
            condition,
            str(nested.get("suite", row.get("suite"))),
            int(nested.get("task_id", row.get("task_id", -1))),
            int(nested.get("seed_index", row.get("seed_index", -1))),
            int(nested.get("init_state_id", row.get("init_state_id", -1))),
        )
    return condition, str(row.get("paired_variant_id", row.get("variant_id", "")))


def _load_resume_rows(
    output_path: Path,
    *,
    policy_name: str,
    manifest_sha256: str,
) -> list[dict[str, Any]]:
    if not output_path.exists():
        return []
    rows: list[dict[str, Any]] = []
    seen: set[tuple[Any, ...]] = set()
    for line_number, line in enumerate(output_path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{output_path}:{line_number}: invalid JSONL") from exc
        if str(row.get("policy_name")) != policy_name:
            raise ValueError(f"resume file policy_name does not match {policy_name!r}")
        if str(row.get("manifest_sha256")) != manifest_sha256:
            raise ValueError("resume file was produced from a different manifest")
        if row.get("policy_seed_protocol") not in {
            "paired-key-sha256-v1", "deterministic-openvla-eval-v1"
        }:
            # Evaluations produced before paired policy seeding are valid
            # rollouts but cannot be mixed into a reproducible paired run.
            continue
        if not bool(row.get("execution_valid")) or row.get("error") not in (None, "", {}):
            continue
        key = _execution_key(row)
        if key in seen:
            raise ValueError(f"resume file contains duplicate completed execution {key!r}")
        seen.add(key)
        rows.append(row)
    return rows


def run(args: argparse.Namespace) -> int:
    manifest_path = Path(args.manifest).resolve()
    manifest_bytes = manifest_path.read_bytes()
    manifest = json.loads(manifest_bytes)
    manifest_digest = hashlib.sha256(manifest_bytes).hexdigest()
    libero_root = Path(args.libero_root).resolve()
    manifest_api.validate_manifest(manifest, libero_root=libero_root)

    candidates = _subset_entries(manifest, args.subset_spec, manifest_digest)
    max_episodes = len(candidates) if args.max_episodes is None else int(args.max_episodes)
    if max_episodes <= 0:
        raise ValueError("--max-episodes must be positive")
    selected = select_entries(
        candidates,
        max_episodes=max_episodes,
        selection=args.selection,
        suites=_csv_values(args.suites),
        modalities=_csv_values(args.modalities),
        perturbations=_csv_values(args.perturbations),
        severities=_csv_values(args.severities),
        seed_indices=[int(value) for value in _csv_values(args.seed_indices)],
        variant_ids=_csv_values(args.variant_ids),
    )

    condition_mode = str(args.condition or ("paired" if args.paired_clean else "perturbed"))
    clean_entries = deduplicate_clean_entries(selected) if condition_mode in {"clean", "paired"} else []
    perturbed_entries = [dict(row) for row in selected] if condition_mode in {"perturbed", "paired"} else []
    clean_entries = shard_entries(
        clean_entries,
        num_shards=int(args.num_shards),
        shard_index=int(args.shard_index),
        clean=True,
    )
    perturbed_entries = shard_entries(
        perturbed_entries,
        num_shards=int(args.num_shards),
        shard_index=int(args.shard_index),
        clean=False,
    )
    planned_rollouts = len(clean_entries) + len(perturbed_entries)
    if planned_rollouts > SMALL_SCALE_SAFETY_LIMIT and not args.allow_large_run:
        raise ValueError(
            f"small-scale evaluation is capped at {SMALL_SCALE_SAFETY_LIMIT} rollouts; "
            "pass --allow-large-run only after validation"
        )

    if args.dry_run:
        print(json.dumps({
            "selected_manifest_rows": len(selected),
            "clean_rollouts": len(clean_entries),
            "perturbed_rollouts": len(perturbed_entries),
            "planned_rollouts": planned_rollouts,
            "condition": condition_mode,
            "num_shards": int(args.num_shards),
            "shard_index": int(args.shard_index),
            "policy": args.policy,
            "manifest_sha256": manifest_digest,
        }, indent=2))
        return 0

    # Delay MuJoCo and model imports so selection and dry runs are data-only.
    from libero.libero.benchmark.vla_policy import create_policy
    from libero.libero.envs import OffScreenRenderEnv
    from libero.libero.envs.multimodal_perturbations import PerturbationSchedule

    run_seed = int(manifest.get("benchmark", {}).get("seed", manifest.get("seed", 0)))
    policy_kwargs = json.loads(args.policy_kwargs) if args.policy_kwargs else {}
    if str(args.policy).lower() == "random":
        policy_kwargs.setdefault("seed", run_seed)
    if args.checkpoint:
        policy_key = str(args.policy).lower()
        checkpoint_key = (
            "checkpoint_path"
            if policy_key in {
                "external", "checkpoint", "openpi", "pi0", "pi05",
                "pi0_libero", "pi05_libero",
            } or ":" in args.policy
            else "model_path"
        )
        policy_kwargs.setdefault(checkpoint_key, args.checkpoint)
    if args.policy_target:
        policy_kwargs.setdefault("target", args.policy_target)
    selected_suites = {str(entry["suite"]) for entry in clean_entries + perturbed_entries}
    if not selected_suites:
        raise ValueError("this shard has zero execution units")
    if len(selected_suites) != 1 and str(args.policy).lower() in {"openvla_oft", "oft"}:
        raise ValueError(
            "OpenVLA-OFT evaluation must select exactly one suite so its action normalization key is unambiguous"
        )
    if len(selected_suites) == 1 and str(args.policy).lower() in {
        "openvla", "openvla_generic", "openvla_oft", "oft",
        "openpi", "pi0", "pi05", "pi0_libero", "pi05_libero",
        "groot", "groot_n1", "groot-n1", "gr00t_n1", "gr00t-n1",
    }:
        policy_kwargs.setdefault("suite", next(iter(selected_suites)))
    policy = create_policy(args.policy, **policy_kwargs)
    policy_name = args.policy_name or policy.name
    policy_metadata = {
        "policy_type": str(args.policy),
        "checkpoint": str(args.checkpoint) if args.checkpoint else None,
    }
    adapter = getattr(policy, "adapter", None)
    if adapter is not None and getattr(adapter, "unnorm_key", None) is not None:
        policy_metadata["unnorm_key"] = str(adapter.unnorm_key)
    policy_metadata["rng_protocol"] = (
        "deterministic-openvla-eval-v1"
        if str(args.policy).lower() in {"openvla_oft", "oft", "openvla", "openvla_generic"}
        else "paired-key-sha256-v1"
    )
    if len(selected_suites) == 1 and str(args.policy).lower() in {"openvla_oft", "oft"}:
        suite = next(iter(selected_suites))
        expected_keys = {suite, f"{suite}_no_noops"}
        if policy_metadata.get("unnorm_key") not in expected_keys:
            raise ValueError(
                f"OpenVLA-OFT resolved normalization key {policy_metadata.get('unnorm_key')!r}; "
                f"expected one of {sorted(expected_keys)!r}"
            )
    print(json.dumps({"policy_metadata": policy_metadata}, sort_keys=True), flush=True)
    schedule = PerturbationSchedule(perturbed_entries, seed=run_seed)
    output_path = Path(args.output).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    results = _load_resume_rows(
        output_path,
        policy_name=policy_name,
        manifest_sha256=manifest_digest,
    ) if args.resume else []
    completed = {_execution_key(row) for row in results}
    work: list[dict[str, Any]] = []
    for condition, entries in (("clean", clean_entries), ("perturbed", perturbed_entries)):
        for entry in entries:
            item = dict(entry)
            item["_condition"] = condition
            expected_key = (
                ("clean", *_pairing_tuple(item))
                if condition == "clean"
                else ("perturbed", str(item["variant_id"]))
            )
            if expected_key not in completed:
                work.append(item)

    try:
        with output_path.open("w", encoding="utf-8") as log:
            for row in results:
                _write_jsonl_row(log, row)
            for (_condition, _suite, _task_id, _task_name, bddl_file, init_file), entries in _task_groups_by_condition(work).items():
                bddl_path = libero_root / "bddl_files" / str(bddl_file)
                init_path = libero_root / "init_files" / str(init_file)
                env = None
                try:
                    init_states = _load_states(init_path)
                    distractor_pool = max(
                        (int(entry.get("parameters", {}).get("num_objects", 0))
                         for entry in entries if entry.get("kind") == "distractor_object"),
                        default=0,
                    )
                    env_kwargs = {
                        "bddl_file_name": str(bddl_path),
                        "camera_heights": int(args.camera_height),
                        "camera_widths": int(args.camera_width),
                        "render_gpu_device_id": int(args.render_gpu_device_id),
                        "hard_reset": False,
                        "multimodal_seed": run_seed,
                    }
                    if _condition == "perturbed":
                        env_kwargs.update(
                            multimodal_schedule=schedule,
                            benchmark_distractor_pool=distractor_pool,
                        )
                    env = OffScreenRenderEnv(**env_kwargs)
                    env.seed(run_seed)

                    for entry in entries:
                        horizon = int(args.max_steps) if int(args.max_steps) > 0 else TASK_MAX_STEPS[str(entry["suite"])]
                        result = execute_policy_episode(
                            entry,
                            env=env,
                            init_states=init_states,
                            policy=policy,
                            policy_name=policy_name,
                            condition=_condition,
                            max_steps=horizon,
                            num_steps_wait=int(args.num_steps_wait),
                            manifest_sha256=manifest_digest,
                            diagnostic_dir=(
                                Path(args.diagnostic_dir).resolve() if args.diagnostic_dir else None
                            ),
                            diagnostic_frame_interval=int(args.diagnostic_frame_interval),
                        )
                        result["policy_metadata"] = policy_metadata
                        results.append(result)
                        _write_jsonl_row(log, result)
                        print(
                            f"[{len(results)}/{planned_rollouts}] {result['variant_id']} "
                            f"valid={result['execution_valid']} success={result['success']} "
                            f"steps={result['episode_length']}",
                            flush=True,
                        )
                        if getattr(args, "fail_fast_infrastructure", False) and not result["execution_valid"]:
                            print(json.dumps({"aborted_infrastructure_error": result["error"]}), flush=True)
                            return 1
                except Exception as exc:
                    for entry in entries:
                        expected_key = (
                            ("clean", *_pairing_tuple(entry))
                            if _condition == "clean"
                            else ("perturbed", str(entry["variant_id"]))
                        )
                        if expected_key in {_execution_key(row) for row in results}:
                            continue
                        result = _result_base(
                            entry,
                            policy_name=policy_name,
                            condition=_condition,
                            manifest_sha256=manifest_digest,
                        )
                        result["policy_metadata"] = policy_metadata
                        result["error"] = {
                            "stage": "task_load",
                            "type": type(exc).__name__,
                            "message": str(exc),
                        }
                        results.append(result)
                        _write_jsonl_row(log, result)
                        if getattr(args, "fail_fast_infrastructure", False):
                            return 1
                finally:
                    if env is not None:
                        env.close()
    finally:
        policy.close()

    valid = sum(bool(row["execution_valid"]) for row in results)
    successes = sum(bool(row["success"]) for row in results)
    print(json.dumps({
        "rollouts": len(results),
        "execution_valid": valid,
        "successes": successes,
        "success_rate": successes / len(results) if results else 0.0,
        "output": str(output_path),
    }, indent=2))
    return 0 if valid == len(results) else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default=str(ROOT / "benchmark_manifest.json"))
    parser.add_argument("--subset-spec", default="", help="Audited JSON file containing variant_ids")
    parser.add_argument("--output", default=str(ROOT / "results" / "vla_evaluation.jsonl"))
    parser.add_argument("--libero-root", default=str(DEFAULT_LIBERO_ROOT))
    parser.add_argument(
        "--policy", default="mock",
        help="mock, random, pi05, openvla, openvla_oft, external, or module:factory",
    )
    parser.add_argument("--policy-name", default="", help="Stable name written to every result row")
    parser.add_argument("--checkpoint", default="", help="Checkpoint path for pi05/OpenVLA/external")
    parser.add_argument("--policy-target", default="", help="module:factory used with --policy external")
    parser.add_argument("--policy-kwargs", default="", help="JSON object passed to the policy constructor")
    parser.add_argument("--selection", choices=("balanced", "prefix"), default="balanced")
    parser.add_argument(
        "--max-episodes", type=int, default=None,
        help="Number of perturbed manifest rows (default: all subset rows, otherwise 1)",
    )
    parser.add_argument("--allow-large-run", action="store_true")
    parser.add_argument("--condition", choices=("clean", "perturbed", "paired"), default="")
    parser.add_argument("--resume", action="store_true", help="Keep valid rows and execute missing/invalid rows")
    parser.add_argument("--fail-fast-infrastructure", action="store_true",
                        help="Stop after the first execution error; policy failures still count normally")
    parser.add_argument("--num-shards", type=int, default=1)
    parser.add_argument("--shard-index", type=int, default=0)
    paired_group = parser.add_mutually_exclusive_group()
    paired_group.add_argument("--paired-clean", dest="paired_clean", action="store_true")
    paired_group.add_argument("--no-paired-clean", dest="paired_clean", action="store_false")
    parser.set_defaults(paired_clean=True)
    parser.add_argument("--suites", default="")
    parser.add_argument("--modalities", default=",".join(DEFAULT_MODALITIES))
    parser.add_argument("--perturbations", default="")
    parser.add_argument("--severities", default="")
    parser.add_argument("--seed-indices", default="")
    parser.add_argument("--variant-ids", default="")
    parser.add_argument("--max-steps", type=int, default=0)
    parser.add_argument("--num-steps-wait", type=int, default=10)
    parser.add_argument("--camera-height", type=int, default=128)
    parser.add_argument("--camera-width", type=int, default=128)
    parser.add_argument("--render-gpu-device-id", type=int, default=-1)
    parser.add_argument(
        "--diagnostic-dir",
        default="",
        help="Optional clean-smoke trace directory; disabled during normal evaluation",
    )
    parser.add_argument("--diagnostic-frame-interval", type=int, default=10)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.max_episodes is None and not args.subset_spec:
        args.max_episodes = 1
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
