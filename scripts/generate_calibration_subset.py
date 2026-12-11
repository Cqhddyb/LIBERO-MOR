#!/usr/bin/env python3
"""Generate the fixed, auditable calibration subset from the full manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any, Mapping, Sequence


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_VERSION = "multimodal-robustness-calibration-v1"
DEFAULT_TASK_IDS = (0, 4, 9)
DEFAULT_PERTURBATIONS = (
    "gaussian_noise",
    "occlusion",
    "camera_pose_shift",
    "paraphrase",
    "distractor_instruction",
    "missing_proprioception",
    "action_delay",
    "object_dynamics",
    "distractor_object",
)
DEFAULT_SEVERITIES = ("easy", "medium", "hard")
DEFAULT_SEED_INDICES = (0, 1, 2)


def _csv(value: str, cast: Any = str) -> tuple[Any, ...]:
    return tuple(cast(part.strip()) for part in str(value).split(",") if part.strip())


def pairing_key(entry: Mapping[str, Any]) -> tuple[str, int, int, int]:
    return (
        str(entry["suite"]),
        int(entry["task_id"]),
        int(entry["seed_index"]),
        int(entry["init_state_id"]),
    )


def build_subset(
    manifest: Mapping[str, Any],
    *,
    manifest_sha256: str,
    task_ids: Sequence[int] = DEFAULT_TASK_IDS,
    perturbations: Sequence[str] = DEFAULT_PERTURBATIONS,
    severities: Sequence[str] = DEFAULT_SEVERITIES,
    seed_indices: Sequence[int] = DEFAULT_SEED_INDICES,
) -> dict[str, Any]:
    suites = tuple(manifest.get("benchmark", {}).get("suites", ()))
    if not suites:
        suites = tuple(sorted({str(row["suite"]) for row in manifest["entries"]}))
    task_ids = tuple(int(value) for value in task_ids)
    perturbations = tuple(str(value) for value in perturbations)
    severities = tuple(str(value) for value in severities)
    seed_indices = tuple(int(value) for value in seed_indices)
    expected = {
        (suite, task_id, kind, severity, seed_index)
        for suite in suites
        for task_id in task_ids
        for kind in perturbations
        for severity in severities
        for seed_index in seed_indices
    }
    selected: dict[tuple[str, int, str, str, int], Mapping[str, Any]] = {}
    for entry in manifest["entries"]:
        key = (
            str(entry["suite"]),
            int(entry["task_id"]),
            str(entry["kind"]),
            str(entry["severity_label"]),
            int(entry["seed_index"]),
        )
        if key not in expected:
            continue
        if key in selected:
            raise ValueError(f"manifest contains duplicate calibration cell {key!r}")
        selected[key] = entry
    missing = sorted(expected - set(selected))
    if missing:
        raise ValueError(f"manifest is missing {len(missing)} calibration cells; first={missing[0]!r}")

    ordered_entries = [selected[key] for key in sorted(expected)]
    task_keys = {(str(row["suite"]), int(row["task_id"])) for row in ordered_entries}
    clean_keys = {pairing_key(row) for row in ordered_entries}
    expected_variants = len(suites) * len(task_ids) * len(perturbations) * len(severities) * len(seed_indices)
    expected_clean = len(suites) * len(task_ids) * len(seed_indices)
    if len(ordered_entries) != expected_variants or len(task_keys) != len(suites) * len(task_ids):
        raise ValueError("calibration subset does not have the requested task/condition Cartesian product")
    if len(clean_keys) != expected_clean:
        raise ValueError(
            f"expected {expected_clean} unique clean pairing keys, found {len(clean_keys)}; "
            "severity and perturbation variants must share paired init states"
        )

    tasks = [
        dict(row)
        for row in manifest.get("tasks", [])
        if (str(row["suite"]), int(row["task_id"])) in task_keys
    ]
    counts = Counter(str(row["suite"]) for row in ordered_entries)
    return {
        "schema_version": SCHEMA_VERSION,
        "source_manifest": {
            "schema_version": manifest.get("schema_version"),
            "sha256": str(manifest_sha256),
        },
        "selection": {
            "suites": list(suites),
            "task_ids": list(task_ids),
            "task_sampling": "first-middle-last",
            "perturbations": list(perturbations),
            "severities": list(severities),
            "seed_indices": list(seed_indices),
        },
        "tasks": tasks,
        "variant_ids": [str(row["variant_id"]) for row in ordered_entries],
        "clean_pairing_keys": [
            {
                "suite": key[0],
                "task_id": key[1],
                "seed_index": key[2],
                "init_state_id": key[3],
            }
            for key in sorted(clean_keys)
        ],
        "statistics": {
            "perturbed_rollouts_per_policy": len(ordered_entries),
            "clean_rollouts_per_policy": len(clean_keys),
            "total_rollouts_per_policy": len(ordered_entries) + len(clean_keys),
            "by_suite": dict(sorted(counts.items())),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default=str(ROOT / "benchmark_manifest.json"))
    parser.add_argument("--output", default=str(ROOT / "manifests" / "calibration_subset.json"))
    parser.add_argument("--task-ids", default=",".join(map(str, DEFAULT_TASK_IDS)))
    parser.add_argument("--perturbations", default=",".join(DEFAULT_PERTURBATIONS))
    parser.add_argument("--severities", default=",".join(DEFAULT_SEVERITIES))
    parser.add_argument("--seed-indices", default=",".join(map(str, DEFAULT_SEED_INDICES)))
    args = parser.parse_args()

    manifest_path = Path(args.manifest).resolve()
    raw = manifest_path.read_bytes()
    subset = build_subset(
        json.loads(raw),
        manifest_sha256=hashlib.sha256(raw).hexdigest(),
        task_ids=_csv(args.task_ids, int),
        perturbations=_csv(args.perturbations),
        severities=_csv(args.severities),
        seed_indices=_csv(args.seed_indices, int),
    )
    output = Path(args.output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(subset, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(output), **subset["statistics"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
