"""Freeze a multi-suite paired robustness cell for a real Pi0.5 run."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parents[3]
MANIFEST = ROOT / "experiments/shared/vla-diag-v2-robustness/manifest_v2_core.json"
OUT = Path(__file__).resolve().parent / "subset.json"
SUITES = ("libero_spatial", "libero_object", "libero_goal", "libero_10")
OPERATORS = ("motion_blur", "paraphrase")
SEALED = {7, 8, 9}
SELECTION = {"task_id": 0, "seed_index": 0, "severity_label": "easy"}


def _need(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def _read_manifest(path: Path = MANIFEST) -> tuple[dict[str, Any], str]:
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    value = json.loads(raw)
    _need(isinstance(value, dict), "manifest must be an object")
    return value, hashlib.sha256(raw).hexdigest()


def _kind(row: Mapping[str, Any]) -> str:
    return str(row.get("kind", row.get("perturbation", {}).get("type", "")))


def _cell(row: Mapping[str, Any]) -> tuple[str, int, int, int, str]:
    return (
        str(row["suite"]), int(row["task_id"]), int(row["seed_index"]),
        int(row["init_state_id"]), str(row["severity_label"]),
    )


def build_subset(manifest: Mapping[str, Any], manifest_sha256: str) -> dict[str, Any]:
    selected: list[dict[str, Any]] = []
    for suite in SUITES:
        for operator in OPERATORS:
            rows = [
                dict(row) for row in manifest.get("entries", [])
                if str(row.get("suite")) == suite
                and int(row.get("task_id", -1)) == SELECTION["task_id"]
                and int(row.get("seed_index", -1)) == SELECTION["seed_index"]
                and str(row.get("severity_label")) == SELECTION["severity_label"]
                and _kind(row) == operator
            ]
            _need(len(rows) == 1, f"expected one row for {suite}/{operator}, got {len(rows)}")
            row = rows[0]
            if suite == "libero_object":
                _need(int(row["task_id"]) not in SEALED, "sealed task selected")
            selected.append(row)
    cells = {_cell(row) for row in selected}
    _need(len(cells) == len(SUITES), "selected operators are not paired within each suite")
    ids = [str(row["variant_id"]) for row in selected]
    _need(len(ids) == len(set(ids)), "variant IDs are not unique")
    return {
        "schema_version": "vla-diag-v2-paired-pilot-subset-v3",
        "experiment": "codex-061-v2-pi05-multisuite-robustness",
        "status": "planned",
        "source_manifest": {
            "path": "experiments/shared/vla-diag-v2-robustness/manifest_v2_core.json",
            "sha256": manifest_sha256,
        },
        "selection": {
            "suites": list(SUITES),
            "operators": list(OPERATORS),
            "task_id": SELECTION["task_id"],
            "seed_index": SELECTION["seed_index"],
            "severity": SELECTION["severity_label"],
            "paired_clean": True,
            "expected_perturbed_rows": len(selected),
            "expected_clean_rows": len(SUITES),
            "expected_rollouts": len(selected) + len(SUITES),
        },
        "variant_ids": ids,
        "score_boundary": {
            "physical_trials": 0,
            "model_scores": 0,
            "native_vla_leaderboard": False,
        },
    }


def validate_subset(subset: Mapping[str, Any], manifest: Mapping[str, Any], manifest_sha256: str) -> None:
    _need(subset.get("schema_version") == "vla-diag-v2-paired-pilot-subset-v3", "schema drift")
    _need(subset.get("status") == "planned", "subset must be planned before rollout")
    _need(subset.get("source_manifest", {}).get("sha256") == manifest_sha256, "source hash drift")
    ids = subset.get("variant_ids")
    _need(isinstance(ids, list) and len(ids) == 8 and len(ids) == len(set(ids)), "variant count drift")
    by_id = {str(row["variant_id"]): row for row in manifest.get("entries", [])}
    rows = [by_id.get(str(value)) for value in ids]
    _need(all(row is not None for row in rows), "unknown variant ID")
    _need(not any(row["suite"] == "libero_object" and int(row["task_id"]) in SEALED for row in rows if row), "sealed task touched")
    _need(subset.get("selection", {}).get("expected_rollouts") == 12, "denominator drift")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    manifest, manifest_sha256 = _read_manifest()
    if args.verify:
        subset = json.loads(args.verify.read_text(encoding="utf-8"))
        validate_subset(subset, manifest, manifest_sha256)
        print(json.dumps({"status": "passed", "variants": len(subset["variant_ids"]), "expected_rollouts": 12}))
        return 0
    subset = build_subset(manifest, manifest_sha256)
    validate_subset(subset, manifest, manifest_sha256)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(subset, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": "passed", "out": str(args.out), "variants": 8, "expected_rollouts": 12}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
