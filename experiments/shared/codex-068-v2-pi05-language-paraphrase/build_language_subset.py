"""Build the Codex 068 selector against the frozen v2 manifest.

The selector is intentional: evaluate_vla and replay_cpu both consume the
original v2 entries, preserving their global ``episode`` IDs and therefore the
same perturbation schedule boundary as the previously admitted Codex 063 run.
No new physics manifest is created for the rollout.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parents[3]
CORE = ROOT / "experiments/shared/vla-diag-v2-robustness/manifest_v2_core.json"
OUT = Path(__file__).resolve().parent / "subset_pi05_language_paraphrase_v1.json"
SUITES = ("libero_spatial", "libero_object", "libero_goal", "libero_10")
TASK_IDS = (0, 1, 2)
SEALED = {7, 8, 9}


def _api():
    path = ROOT / "libero/libero/benchmark/multimodal_manifest.py"
    spec = importlib.util.spec_from_file_location("codex068_subset_manifest_api", path)
    if spec is None or spec.loader is None:
        raise ImportError(path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _kind(row: Mapping[str, Any]) -> str:
    value = row.get("kind", row.get("perturbation", {}))
    if isinstance(value, Mapping):
        value = value.get("type", value.get("kind", ""))
    return str(value)


def _source_hash(manifest: Mapping[str, Any]) -> str:
    # evaluate_vla uses manifest_digest(), which is the canonical v2 digest,
    # not a checkout-byte hash.  Use the same authoritative implementation.
    return str(_api().manifest_sha256(manifest))


def build_subset(manifest: Mapping[str, Any]) -> dict[str, Any]:
    api = _api()
    api.validate_manifest(manifest, libero_root=ROOT / "libero/libero")
    selected: list[dict[str, Any]] = []
    for suite in SUITES:
        rows = [
            dict(row) for row in manifest.get("entries", [])
            if str(row.get("suite")) == suite
            and int(row.get("task_id", -1)) in TASK_IDS
            and int(row.get("seed_index", -1)) == 0
            and str(row.get("severity_label")) == "easy"
            and _kind(row) == "paraphrase"
        ]
        if len(rows) != len(TASK_IDS):
            raise ValueError(f"expected 3 rows for {suite}, found {len(rows)}")
        rows.sort(key=lambda row: int(row["task_id"]))
        if suite == "libero_object" and any(int(row["task_id"]) in SEALED for row in rows):
            raise ValueError("sealed task selected")
        selected.extend(rows)
    ids = [str(row["variant_id"]) for row in selected]
    if len(ids) != 12 or len(ids) != len(set(ids)):
        raise ValueError("variant ID denominator drift")
    return {
        "schema_version": "vla-diag-v2-full-process-paired-subset-v1",
        "experiment": "codex-068-v2-pi05-language-paraphrase",
        "status": "planned",
        "source_manifest": {
            "path": "experiments/shared/vla-diag-v2-robustness/manifest_v2_core.json",
            "sha256": _source_hash(manifest),
        },
        "selection": {
            "suites": list(SUITES),
            "task_ids": list(TASK_IDS),
            "operator": "paraphrase",
            "family": "language",
            "severity": "easy",
            "seed_index": 0,
            "paired_clean": True,
            "expected_perturbed_rows": 12,
            "expected_clean_rows": 12,
            "expected_rollouts": 24,
            "preserve_source_episode_ids": True,
        },
        "variant_ids": ids,
        "score_boundary": {
            "physical_trials": 0,
            "model_scores": 0,
            "native_vla_leaderboard": False,
        },
    }


def validate_subset(subset: Mapping[str, Any], manifest: Mapping[str, Any]) -> None:
    if subset.get("schema_version") != "vla-diag-v2-full-process-paired-subset-v1":
        raise ValueError("schema drift")
    if subset.get("status") != "planned":
        raise ValueError("subset must be planned before rollout")
    if subset.get("source_manifest", {}).get("sha256") != _source_hash(manifest):
        raise ValueError("source manifest hash drift")
    ids = subset.get("variant_ids")
    if not isinstance(ids, list) or len(ids) != 12 or len(ids) != len(set(ids)):
        raise ValueError("variant denominator drift")
    by_id = {str(row["variant_id"]): row for row in manifest.get("entries", [])}
    rows = [by_id.get(str(value)) for value in ids]
    if any(row is None for row in rows):
        raise ValueError("unknown variant ID")
    if any(row["kind"] != "paraphrase" or row["severity_label"] != "easy" or int(row["seed_index"]) != 0 for row in rows if row):
        raise ValueError("selection condition drift")
    if any(row["suite"] == "libero_object" and int(row["task_id"]) in SEALED for row in rows if row):
        raise ValueError("sealed task touched")
    if not subset["selection"].get("preserve_source_episode_ids"):
        raise ValueError("source episode IDs must be preserved")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    manifest = _load(CORE)
    subset = build_subset(manifest)
    if args.verify:
        existing = _load(args.verify)
        validate_subset(existing, manifest)
        print(json.dumps({"status": "passed", "variants": len(existing["variant_ids"]), "expected_rollouts": 24}))
        return 0
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(subset, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": "planned", "out": str(args.out), "variants": 12, "expected_rollouts": 24}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
