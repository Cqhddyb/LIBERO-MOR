#!/usr/bin/env python3
"""Execute a bounded validation sample from a benchmark manifest.

The default run selects one easy, seed-zero entry from each modality (five
episodes) and uses a deterministic zero-action policy.  It is intentionally
bounded for integration validation, not for producing benchmark results.

Use ``scripts/run_headless.py`` to configure EGL/Xvfb before this module
imports LIBERO and MuJoCo.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LIBERO_ROOT = ROOT / "libero" / "libero"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
DEFAULT_MODALITIES = ("vision", "language", "proprioception", "action", "environment")
TASK_MAX_STEPS = {
    "libero_spatial": 220,
    "libero_object": 280,
    "libero_goal": 300,
    "libero_10": 520,
}
SMALL_SCALE_SAFETY_LIMIT = 32


def _load_manifest_module():
    source = ROOT / "libero" / "libero" / "benchmark" / "multimodal_manifest.py"
    spec = importlib.util.spec_from_file_location("libero_execution_manifest", source)
    if spec is None or spec.loader is None:
        raise ImportError(source)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


manifest_api = _load_manifest_module()


def manifest_digest(manifest: Mapping[str, Any], raw_bytes: bytes) -> str:
    """Return the stable run hash for a manifest.

    Manifest v2 is generated with the canonical JSON serializer and therefore
    must not depend on the checkout's CRLF/LF line endings.  Legacy manifests
    retain their historical byte hash so old receipts are not reinterpreted.
    """
    if manifest.get("schema_version") == getattr(
        manifest_api, "V2_SCHEMA_VERSION", "vla-diag-manifest-v2"
    ):
        return str(manifest_api.manifest_sha256(manifest))
    return hashlib.sha256(raw_bytes).hexdigest()


def _csv_values(value: str) -> list[str]:
    return [part.strip() for part in str(value).split(",") if part.strip()]


def required_distractor_pool(entry: Mapping[str, Any], *, condition: str = "perturbed") -> int:
    """Gate 0.1: exact compiled distractor count (0 for clean, s=0, and all non-distractor ops)."""
    if str(condition).lower() != "perturbed":
        return 0
    if bool(entry.get("s0_identity", False)):
        return 0
    pert_field = entry.get("perturbation")
    fallback_kind = pert_field.get("type", "") if isinstance(pert_field, Mapping) else (pert_field or "")
    kind = str(entry.get("kind", fallback_kind))
    if kind != "distractor_object":
        return 0
    raw_sev = entry.get(
        "severity_level",
        entry.get("severity", pert_field.get("severity_level", 0) if isinstance(pert_field, Mapping) else 0),
    )
    if isinstance(raw_sev, str):
        sev_map = {"s0": 0, "clean": 0, "none": 0, "easy": 1, "s1": 1, "medium": 2, "s2": 2, "hard": 3, "s3": 3}
        severity = sev_map.get(raw_sev.strip().lower(), 0)
    else:
        severity = int(raw_sev)
    if severity <= 0:
        return 0
    return max(0, int(entry.get("parameters", {}).get("num_objects", 0)))


def select_entries(
    entries: Sequence[Mapping[str, Any]],
    *,
    max_episodes: int,
    selection: str = "balanced",
    suites: Sequence[str] = (),
    modalities: Sequence[str] = (),
    perturbations: Sequence[str] = (),
    severities: Sequence[str] = (),
    seed_indices: Sequence[int] = (),
    variant_ids: Sequence[str] = (),
) -> list[dict[str, Any]]:
    """Filter and deterministically sample manifest entries."""
    suite_set = set(suites)
    modality_set = set(modalities)
    perturbation_set = set(perturbations)
    severity_set = set(severities)
    seed_set = {int(value) for value in seed_indices}
    id_set = set(variant_ids)

    filtered = []
    for raw in entries:
        row = dict(raw)
        perturbation = row.get("perturbation", {})
        modality = str(perturbation.get("modality", row.get("modality", "")))
        kind = str(perturbation.get("type", row.get("kind", "")))
        severity = str(perturbation.get("severity", row.get("severity_label", "")))
        if suite_set and row.get("suite") not in suite_set:
            continue
        if modality_set and modality not in modality_set:
            continue
        if perturbation_set and kind not in perturbation_set:
            continue
        if severity_set and severity not in severity_set:
            continue
        if seed_set and int(row.get("seed_index", -1)) not in seed_set:
            continue
        if id_set and row.get("variant_id") not in id_set:
            continue
        filtered.append(row)

    if not filtered:
        raise ValueError("entry filters selected zero manifest rows")
    if selection == "prefix" or id_set:
        return filtered[:max_episodes]
    if selection != "balanced":
        raise ValueError("selection must be 'balanced' or 'prefix'")

    modality_order = list(modalities) if modalities else list(DEFAULT_MODALITIES)
    buckets: dict[str, dict[str, list[dict[str, Any]]]] = {name: {} for name in modality_order}
    for row in filtered:
        modality = str(row.get("perturbation", {}).get("modality", row.get("modality", "")))
        kind = str(row.get("perturbation", {}).get("type", row.get("kind", "")))
        buckets.setdefault(modality, {}).setdefault(kind, []).append(row)

    selected: list[dict[str, Any]] = []
    repetition = 0
    max_kinds = max((len(by_kind) for by_kind in buckets.values()), default=0)
    while len(selected) < max_episodes:
        progressed = False
        for kind_index in range(max_kinds):
            for modality in modality_order:
                by_kind = buckets.get(modality, {})
                kinds = list(by_kind)
                if kind_index >= len(kinds):
                    continue
                bucket = by_kind[kinds[kind_index]]
                if repetition >= len(bucket):
                    continue
                selected.append(bucket[repetition])
                progressed = True
                if len(selected) == max_episodes:
                    break
            if len(selected) == max_episodes:
                break
        if not progressed:
            break
        repetition += 1
    return selected


def _jsonable(value: Any) -> Any:
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, (np.integer, np.floating)):
        return value.item()
    if isinstance(value, Path):
        return str(value)
    return value


def _load_states(path: Path) -> np.ndarray:
    import torch

    try:
        value = torch.load(path, map_location="cpu", weights_only=False)
    except TypeError:
        value = torch.load(path, map_location="cpu")
    if hasattr(value, "detach"):
        value = value.detach().cpu().numpy()
    states = np.asarray(value)
    return states[None, :] if states.ndim == 1 else states


def _observation_signature(obs: Any, language: str) -> dict[str, Any]:
    signature: dict[str, Any] = {"language": str(language), "images": {}, "proprioception": {}}
    if not isinstance(obs, Mapping):
        signature["raw_type"] = type(obs).__name__
        return signature
    for key, value in obs.items():
        if not isinstance(value, np.ndarray):
            continue
        record = {"shape": list(value.shape), "dtype": str(value.dtype)}
        if value.ndim == 3 and value.shape[-1] >= 3 and (key.endswith("_image") or key == "render"):
            record["mean"] = float(np.asarray(value, dtype=np.float64).mean())
            signature["images"][key] = record
        elif np.issubdtype(value.dtype, np.number):
            signature["proprioception"][key] = record
    return signature


def _variant_contract_errors(entry: Mapping[str, Any], variant: Mapping[str, Any] | None) -> list[str]:
    if not isinstance(variant, Mapping):
        return ["environment did not expose an active TaskVariant"]
    checks: dict[str, Any] = {
        "variant_id": entry.get("variant_id"),
        "kind": entry.get("kind"),
        "severity": int(entry.get("severity", 0)),
        "seed": int(entry.get("seed", 0)),
        "implementation_level": entry.get("implementation_level"),
        "protocol_parameters": entry.get("parameters", {}),
    }
    if "s0_identity" in entry and "s0_identity" in variant:
        checks["s0_identity"] = bool(entry.get("s0_identity", False))
    errors = []
    for field, expected in checks.items():
        if variant.get(field) != expected:
            errors.append(f"TaskVariant.{field}={variant.get(field)!r}, expected {expected!r}")
    return errors


def _base_result(entry: Mapping[str, Any], policy_name: str) -> dict[str, Any]:
    return {
        "variant_id": entry.get("variant_id"),
        "episode": int(entry.get("episode", -1)),
        "suite": entry.get("suite"),
        "task_id": int(entry.get("task_id", -1)),
        "task_name": entry.get("task_name"),
        "init_state_id": int(entry.get("init_state_id", -1)),
        "seed_index": int(entry.get("seed_index", -1)),
        "seed": int(entry.get("seed", 0)),
        "s0_identity": bool(entry.get("s0_identity", int(entry.get("severity", 0)) == 0)),
        "perturbation": entry.get("perturbation"),
        "parameters": entry.get("parameters"),
        "policy": policy_name,
        "execution_valid": False,
        "success": False,
        "success_checker": "env.check_success()",
        "success_checker_called": False,
        "steps": 0,
        "terminated": False,
        "stages": {
            "task_loaded": False,
            "variant_contract_verified": False,
            "paired_init_state_loaded": False,
            "rollout_completed": False,
            "perturbation_applied": False,
        },
        "error": None,
    }


def _failure_result(entry: Mapping[str, Any], policy_name: str, stage: str, exc: BaseException) -> dict[str, Any]:
    row = _base_result(entry, policy_name)
    row["error"] = {"stage": stage, "type": type(exc).__name__, "message": str(exc)}
    return row


def _execute_episode(
    entry: Mapping[str, Any],
    *,
    env: Any,
    init_states: np.ndarray,
    adapter: Any,
    policy_name: str,
    max_steps: int,
    num_steps_wait: int,
    make_vla_observation: Any,
) -> dict[str, Any]:
    row = _base_result(entry, policy_name)
    started = time.monotonic()
    checker_available = False
    wait_steps = max(0, int(num_steps_wait))
    try:
        row["stages"]["task_loaded"] = True
        init_state_id = int(entry["init_state_id"])
        if not 0 <= init_state_id < len(init_states):
            raise IndexError(f"init_state_id={init_state_id} outside saved state count {len(init_states)}")

        adapter.reset()
        obs = env.reset(multimodal_episode_index=int(entry["episode"]))
        checker_available = True
        variant = env.get_task_variant()
        contract_errors = _variant_contract_errors(entry, variant)
        if contract_errors:
            raise ValueError("; ".join(contract_errors))
        row["stages"]["variant_contract_verified"] = True
        row["active_task_variant"] = variant

        if wait_steps > 0 and hasattr(env, "set_wait_phase"):
            env.set_wait_phase(True)
        try:
            obs = env.set_init_state(init_states[init_state_id])
            row["stages"]["paired_init_state_loaded"] = True
            terminated = False
            for _ in range(wait_steps):
                action = np.zeros(7, dtype=np.float32)
                action[-1] = -1.0
                step_output = env.step(action)
                obs = step_output[0] if isinstance(step_output, tuple) else step_output
                if isinstance(step_output, tuple) and len(step_output) >= 3 and bool(step_output[2]):
                    terminated = True
                    break
        finally:
            if wait_steps > 0 and hasattr(env, "set_wait_phase"):
                env.set_wait_phase(False)
        if wait_steps > 0 and hasattr(env, "on_wait_complete"):
            obs = env.on_wait_complete(obs)

        row["initial_observation"] = _observation_signature(
            obs, getattr(env, "language_instruction", "")
        )
        if not row["initial_observation"]["images"]:
            raise RuntimeError("reset observation contains no RGB camera images")

        steps = 0
        while steps < max_steps and not terminated:
            language = getattr(env, "language_instruction", "")
            action = np.asarray(adapter.predict(make_vla_observation(obs, language)), dtype=np.float32).reshape(-1)
            if action.size != 7 or not np.all(np.isfinite(action)):
                raise ValueError(f"policy returned invalid action shape/values: {action.shape}")
            step_output = env.step(action)
            steps += 1
            if isinstance(step_output, tuple):
                obs = step_output[0]
                terminated = len(step_output) >= 3 and bool(step_output[2])
            else:
                obs = step_output
        row["steps"] = steps
        row["terminated"] = terminated
        row["stages"]["rollout_completed"] = True
    except Exception as exc:
        row["error"] = {
            "stage": next((name for name, complete in row["stages"].items() if not complete), "rollout"),
            "type": type(exc).__name__,
            "message": str(exc),
        }
    finally:
        if checker_available:
            try:
                # Direct passthrough to LIBERO env._check_success(); never infer from Gym done.
                row["success"] = bool(env.check_success())
                row["success_checker_called"] = True
            except Exception as exc:
                if row["error"] is None:
                    row["error"] = {
                        "stage": "success_checker",
                        "type": type(exc).__name__,
                        "message": str(exc),
                    }
        try:
            metadata = env.get_perturbation_metadata()
            row["multimodal"] = metadata
            level = str(entry.get("implementation_level", ""))
            applied = bool(metadata.get("application", {}).get(level, False))
            row["stages"]["perturbation_applied"] = applied
            if not applied and row["error"] is None:
                row["error"] = {
                    "stage": "perturbation_applied",
                    "type": "RuntimeError",
                    "message": f"controller did not confirm application level {level!r}",
                }
        except Exception as exc:
            if row["error"] is None:
                row["error"] = {
                    "stage": "metadata",
                    "type": type(exc).__name__,
                    "message": str(exc),
                }
        row["duration_seconds"] = round(time.monotonic() - started, 6)

    row["execution_valid"] = bool(
        row["error"] is None
        and row["success_checker_called"]
        and all(row["stages"].values())
    )
    return row


def _summary(results: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    total = len(results)
    valid = sum(bool(row.get("execution_valid")) for row in results)
    successes = sum(bool(row.get("success")) for row in results)
    return {
        "episodes_attempted": total,
        "episodes_execution_valid": valid,
        "episodes_execution_failed": total - valid,
        "task_successes": successes,
        "task_success_rate": successes / total if total else 0.0,
        "by_modality": dict(sorted(Counter(
            str(row.get("perturbation", {}).get("modality", "unknown")) for row in results
        ).items())),
        "all_success_checkers_called": all(bool(row.get("success_checker_called")) for row in results),
    }


def _write_result(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2, default=_jsonable) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def run(args: argparse.Namespace) -> int:
    manifest_path = Path(args.manifest).resolve()
    manifest_bytes = manifest_path.read_bytes()
    manifest = json.loads(manifest_bytes)
    libero_root = Path(args.libero_root).resolve()
    manifest_api.validate_manifest(manifest, libero_root=libero_root)

    max_episodes = int(args.max_episodes)
    if max_episodes <= 0:
        raise ValueError("--max-episodes must be positive for bounded validation")
    if max_episodes > SMALL_SCALE_SAFETY_LIMIT and not args.allow_large_run:
        raise ValueError(
            f"small-scale validation is capped at {SMALL_SCALE_SAFETY_LIMIT} episodes; "
            "pass --allow-large-run only after validation is complete"
        )

    selected = select_entries(
        manifest["entries"],
        max_episodes=max_episodes,
        selection=args.selection,
        suites=_csv_values(args.suites),
        modalities=_csv_values(args.modalities),
        perturbations=_csv_values(args.perturbations),
        severities=_csv_values(args.severities),
        seed_indices=[int(value) for value in _csv_values(args.seed_indices)],
        variant_ids=_csv_values(args.variant_ids),
    )
    output_path = Path(args.output).resolve()
    run_info = {
        "engine_version": "benchmark-execution-v2",
        "artifact_type": "episode_execution_results",
        "manifest": str(manifest_path),
        "manifest_sha256": manifest_digest(manifest, manifest_bytes),
        "policy": args.policy,
        "selection": args.selection,
        "requested_max_episodes": max_episodes,
        "selected_episodes": len(selected),
        "max_steps_override": int(args.max_steps),
        "num_steps_wait": int(args.num_steps_wait),
        "camera_height": int(args.camera_height),
        "camera_width": int(args.camera_width),
        "headless_backend": os.getenv("MUJOCO_GL", "unset"),
        "dry_run": bool(args.dry_run),
    }

    if args.dry_run:
        payload = {"run": run_info, "summary": {"planned_episodes": len(selected)}, "episodes": selected}
        _write_result(output_path, payload)
        print(f"planned {len(selected)} episodes; output={output_path}")
        return 0

    from libero.libero.benchmark.vla_adapters import create_adapter, make_vla_observation
    from libero.libero.envs import OffScreenRenderEnv
    from libero.libero.envs.multimodal_perturbations import PerturbationSchedule

    run_seed = int(manifest.get("benchmark", {}).get("seed", manifest.get("seed", 0)))
    policy_kwargs = json.loads(args.policy_kwargs) if args.policy_kwargs else {}
    policy_kwargs.setdefault("seed", run_seed)
    selected_suites = {str(entry["suite"]) for entry in selected}
    if len(selected_suites) == 1 and str(args.policy).lower() in {
        "openvla", "openvla_generic", "openvla_oft", "oft",
        "openpi", "pi0", "pi05", "pi0_libero", "pi05_libero",
        "pi0_fast", "pi0-fast", "pi0_fast_libero",
    }:
        policy_kwargs.setdefault("suite", next(iter(selected_suites)))
    adapter = create_adapter(args.policy, **policy_kwargs)
    policy_name = args.policy_name or adapter.name
    schedule = PerturbationSchedule(selected, seed=run_seed)

    # Gate 0.1: group strictly by required_distractor_pool so s=0 and all 17
    # non-distractor ops compile with benchmark_distractor_pool=0.
    groups: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    for entry in selected:
        pool = required_distractor_pool(entry, condition="perturbed")
        key = (
            entry["suite"], entry["task_id"], entry["task_name"],
            entry["bddl_file"], entry["init_states_file"], pool,
        )
        groups.setdefault(key, []).append(entry)

    results: list[dict[str, Any]] = []
    try:
        for (_suite, _task_id, _task_name, bddl_file, init_file, distractor_pool), entries in groups.items():
            bddl_path = libero_root / "bddl_files" / str(bddl_file)
            init_path = libero_root / "init_files" / str(init_file)
            env = None
            try:
                init_states = _load_states(init_path)
                env = OffScreenRenderEnv(
                    bddl_file_name=str(bddl_path),
                    camera_heights=int(args.camera_height),
                    camera_widths=int(args.camera_width),
                    render_gpu_device_id=int(args.render_gpu_device_id),
                    hard_reset=False,
                    multimodal_schedule=schedule,
                    multimodal_seed=run_seed,
                    benchmark_distractor_pool=int(distractor_pool),
                )
                env.seed(run_seed)
                for entry in entries:
                    horizon = int(args.max_steps) if int(args.max_steps) > 0 else TASK_MAX_STEPS[str(entry["suite"])]
                    result = _execute_episode(
                        entry,
                        env=env,
                        init_states=init_states,
                        adapter=adapter,
                        policy_name=policy_name,
                        max_steps=horizon,
                        num_steps_wait=int(args.num_steps_wait),
                        make_vla_observation=make_vla_observation,
                    )
                    results.append(result)
                    payload = {"run": run_info, "summary": _summary(results), "episodes": results}
                    _write_result(output_path, payload)
                    print(
                        f"[{len(results)}/{len(selected)}] {entry['variant_id']} "
                        f"execution_valid={result['execution_valid']} success={result['success']}",
                        flush=True,
                    )
            except Exception as exc:
                completed_ids = {result["variant_id"] for result in results}
                for entry in entries:
                    if entry.get("variant_id") not in completed_ids:
                        results.append(_failure_result(entry, policy_name, "task_load", exc))
            finally:
                if env is not None:
                    env.close()
    finally:
        adapter.close()

    payload = {"run": run_info, "summary": _summary(results), "episodes": results}
    _write_result(output_path, payload)
    print(json.dumps(payload["summary"], indent=2))
    print(f"output={output_path}")
    return 0 if payload["summary"]["episodes_execution_failed"] == 0 else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default=str(ROOT / "benchmark_manifest.json"))
    parser.add_argument("--output", default=str(ROOT / "results" / "execution_validation.json"))
    parser.add_argument("--libero-root", default=str(DEFAULT_LIBERO_ROOT))
    parser.add_argument("--policy", default="zero", help="zero, random, a built-in VLA, or module:factory")
    parser.add_argument("--policy-name", default="")
    parser.add_argument("--policy-kwargs", default="", help="JSON arguments for the policy adapter")
    parser.add_argument("--selection", choices=("balanced", "prefix"), default="balanced")
    parser.add_argument("--max-episodes", type=int, default=5)
    parser.add_argument("--allow-large-run", action="store_true", help="Override the 32-episode validation cap")
    parser.add_argument("--suites", default="", help="Comma-separated suite filter")
    parser.add_argument("--modalities", default=",".join(DEFAULT_MODALITIES))
    parser.add_argument("--perturbations", default="", help="Comma-separated perturbation filter")
    parser.add_argument(
        "--severities", default="",
        help="Comma-separated severity filter; balanced default order starts at easy",
    )
    parser.add_argument(
        "--seed-indices", default="",
        help="Comma-separated seed-index filter; balanced default order starts at zero",
    )
    parser.add_argument("--variant-ids", default="", help="Comma-separated exact variant IDs")
    parser.add_argument("--max-steps", type=int, default=0, help="0 uses the official suite horizon")
    parser.add_argument("--num-steps-wait", type=int, default=10)
    parser.add_argument("--camera-height", type=int, default=256)
    parser.add_argument("--camera-width", type=int, default=256)
    parser.add_argument("--render-gpu-device-id", type=int, default=-1)
    parser.add_argument("--dry-run", action="store_true", help="Validate and save selection without MuJoCo")
    args = parser.parse_args()
    return run(args)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileNotFoundError, ImportError, ValueError, RuntimeError) as exc:
        print(f"execute_benchmark: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(2)
