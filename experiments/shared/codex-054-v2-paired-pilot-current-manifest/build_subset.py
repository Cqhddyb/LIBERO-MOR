"""Freeze a small paired pilot subset from the current v2 Core manifest.

This is a planning/selection artifact only.  It does not load LIBERO, a policy,
or a GPU.  The subset is deliberately tied to the checked-in manifest bytes so
that an eventual remote rollout cannot silently reuse the stale Codex-037
selection or a different task/init-state pair.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[3]
MANIFEST = ROOT / "experiments" / "shared" / "vla-diag-v2-robustness" / "manifest_v2_core.json"
OUT = Path(__file__).resolve().parent / "subset.json"
SEALED = {7, 8, 9}
OPERATORS = ("motion_blur", "paraphrase", "proprio_sensor_noise", "action_delay", "object_dynamics")
SELECTION = {
    "suite": "libero_spatial",
    "task_id": 0,
    "seed_index": 0,
    "init_state_id": 47,
    "severity": "easy",
}


def _need(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def load_manifest(path: Path = MANIFEST) -> tuple[dict[str, Any], str]:
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    value = json.loads(raw)
    _need(isinstance(value, dict), "manifest must be an object")
    return value, sha256(raw).hexdigest()


def _pair_key(row: Mapping[str, Any]) -> tuple[Any, ...]:
    return (
        str(row["suite"]), int(row["task_id"]), int(row["seed_index"]),
        int(row["init_state_id"]), str(row["severity_label"]),
    )


def build_subset(manifest: Mapping[str, Any], manifest_sha256: str) -> dict[str, Any]:
    rows: dict[str, dict[str, Any]] = {}
    for raw in manifest.get("entries", []):
        row = dict(raw)
        if int(row.get("task_id", -1)) in SEALED and row.get("suite") == "libero_object":
            raise ValueError("sealed libero_object task appeared in source manifest")
        if any(
            (row.get("severity_label") if key == "severity" else row.get(key)) != value
            for key, value in SELECTION.items()
        ):
            continue
        kind = str(row.get("kind", row.get("perturbation", {}).get("type", "")))
        if kind in OPERATORS and str(row.get("severity_label")) == SELECTION["severity"]:
            _need(kind not in rows, f"duplicate current-manifest row for {kind}")
            rows[kind] = row
    _need(set(rows) == set(OPERATORS),
         f"current manifest missing operators: {sorted(set(OPERATORS) - set(rows))}")
    task = rows[OPERATORS[0]]
    variant_ids = [rows[k]["variant_id"] for k in OPERATORS]
    _need(len(set(variant_ids)) == len(variant_ids), "variant IDs are not unique")
    _need(all(_pair_key(rows[k]) == _pair_key(task) for k in OPERATORS),
         "selected perturbations are not paired on the same task/init-state cell")
    return {
        "schema_version": "vla-diag-v2-paired-pilot-subset-v2",
        "status": "planned",
        "source_manifest": {
            "path": "experiments/shared/vla-diag-v2-robustness/manifest_v2_core.json",
            "sha256": manifest_sha256,
        },
        "selection": {
            **SELECTION,
            "paired_clean": True,
            "operators": list(OPERATORS),
            "expected_rollouts": len(OPERATORS) + 1,
        },
        "variant_ids": variant_ids,
        "score_boundary": {
            "physical_trials": 0,
            "model_scores": 0,
            "native_vla_leaderboard": False,
        },
    }


def validate_subset(subset: Mapping[str, Any], manifest: Mapping[str, Any],
                    manifest_sha256: str) -> None:
    _need(subset.get("schema_version") == "vla-diag-v2-paired-pilot-subset-v2",
         "subset schema drift")
    _need(subset.get("status") == "planned", "subset must remain planned before rollout")
    source = subset.get("source_manifest", {})
    _need(source.get("sha256") == manifest_sha256, "source manifest hash mismatch")
    _need(source.get("path") == "experiments/shared/vla-diag-v2-robustness/manifest_v2_core.json",
         "source manifest path drift")
    selection = subset.get("selection", {})
    _need(selection.get("operators") == list(OPERATORS), "operator order drift")
    _need(selection.get("expected_rollouts") == len(OPERATORS) + 1,
         "expected rollout count drift")
    by_id = {str(row["variant_id"]): row for row in manifest["entries"]}
    ids = subset.get("variant_ids", [])
    _need(isinstance(ids, list) and len(ids) == len(OPERATORS),
         "subset variant count drift")
    _need(len(set(ids)) == len(ids), "duplicate subset variant IDs")
    rows = [by_id.get(str(value)) for value in ids]
    _need(all(row is not None for row in rows), "subset references an unknown variant")
    for row in rows:
        assert row is not None
        _need(row["suite"] == SELECTION["suite"] and int(row["task_id"]) == SELECTION["task_id"],
             "subset task drift")
        _need(int(row["seed_index"]) == SELECTION["seed_index"] and
             int(row["init_state_id"]) == SELECTION["init_state_id"],
             "subset pairing drift")
        _need(row["severity_label"] == SELECTION["severity"], "subset severity drift")
        _need(row["kind"] in OPERATORS, "subset operator drift")
        _need(not (row["suite"] == "libero_object" and int(row["task_id"]) in SEALED),
             "sealed task in subset")
    _need({row["kind"] for row in rows} == set(OPERATORS), "subset operator set drift")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    manifest, digest = load_manifest(args.manifest.resolve())
    if args.verify:
        subset = json.loads(args.verify.read_text(encoding="utf-8"))
    else:
        subset = build_subset(manifest, digest)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(subset, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    validate_subset(subset, manifest, digest)
    print(json.dumps({"status": "passed", "manifest_sha256": digest,
                      "variant_ids": subset["variant_ids"],
                      "expected_rollouts": subset["selection"]["expected_rollouts"]},
                     indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
