"""Aggregate the real Codex 057 paired pilot without imputing missing states."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parents[3]
EXPECTED_PERTURBATIONS = {
    "motion_blur", "paraphrase", "proprio_sensor_noise", "action_delay", "object_dynamics",
}


def digest_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def digest_json_document(value: Any) -> str:
    """Hash canonical JSON, independent of LF versus CRLF checkout bytes."""
    canonical = json.dumps(value, indent=2, ensure_ascii=True, sort_keys=False) + "\n"
    return digest_bytes(canonical.encode("utf-8"))


def _read_jsonl(path: Path) -> tuple[list[dict[str, Any]], bytes]:
    raw = path.read_bytes()
    rows = []
    for line_no, line in enumerate(raw.splitlines(), 1):
        if not line.strip():
            continue
        value = json.loads(line)
        if not isinstance(value, dict):
            raise ValueError(f"row {line_no} is not an object")
        rows.append(value)
    return rows, raw


def _perturbation_kind(row: Mapping[str, Any]) -> str | None:
    """Resolve the v2 evaluator's canonical perturbation field.

    Early synthetic rows used ``kind``.  The real evaluator writes
    ``active_task_variant.kind`` and may also expose a top-level
    ``perturbation`` label.  Accepting these equivalent representations keeps
    the frozen six-row denominator intact without accepting an unknown label.
    """
    value = row.get("kind")
    if value is None:
        value = row.get("perturbation")
    if value is None:
        variant = row.get("active_task_variant")
        if isinstance(variant, Mapping):
            value = variant.get("kind")
    if isinstance(value, Mapping):
        for key in ("type", "kind", "name"):
            if value.get(key) is not None:
                return str(value[key])
        return None
    return None if value is None else str(value)


def _state_counts(rows: list[dict[str, Any]], field: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in rows:
        value = row.get(field)
        key = "not_recorded" if value is None else str(value).lower()
        counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items()))


def aggregate(*, results: Path, subset: Path, replay: Path | None = None) -> dict[str, Any]:
    subset_raw = subset.read_bytes()
    subset_obj = json.loads(subset_raw)
    selection = subset_obj.get("selection", {})
    if subset_obj.get("schema_version") != "vla-diag-v2-paired-pilot-subset-v2":
        raise ValueError("Codex 057 requires the frozen subset v2 schema")
    if int(selection.get("expected_rollouts", 0)) != 6:
        raise ValueError("unexpected frozen denominator")
    rows, results_raw = _read_jsonl(results)
    if len(rows) != 6:
        raise ValueError(f"expected exactly 6 result rows, got {len(rows)}")
    conditions = {str(row.get("condition")) for row in rows}
    if conditions != {"clean", "perturbed"}:
        raise ValueError(f"unexpected conditions: {sorted(conditions)}")
    clean = [row for row in rows if row.get("condition") == "clean"]
    perturbed = [row for row in rows if row.get("condition") == "perturbed"]
    if len(clean) != 1 or len(perturbed) != 5:
        raise ValueError("paired denominator must be 1 clean + 5 perturbed")
    kinds = {_perturbation_kind(row) for row in perturbed}
    if kinds != EXPECTED_PERTURBATIONS:
        raise ValueError(f"perturbation set mismatch: {sorted(kinds)}")
    invalid = [row for row in rows if not bool(row.get("execution_valid"))]
    if invalid:
        raise ValueError("all rows must be execution_valid before aggregation")
    if any(str(row.get("suite")) == "libero_object" and int(row.get("task_id", -1)) in {7, 8, 9} for row in rows):
        raise ValueError("sealed libero_object tasks 7-9 are forbidden")
    replay_obj = None
    if replay is not None:
        replay_obj = json.loads(replay.read_text(encoding="utf-8"))
        if replay_obj.get("mismatch_count") != 0 or not replay_obj.get("terminal_state_exact") or not replay_obj.get("success_exact"):
            raise ValueError("CPU replay receipt does not pass exactness gates")
    success_rows = [row for row in rows if isinstance(row.get("success"), bool)]
    result = {
        "protocol": "vla-diag-v2-real-pi05-paired-pilot-v1",
        "status": "admitted" if replay_obj is not None else "awaiting_replay",
        "results_sha256": digest_bytes(results_raw),
        "subset_sha256": digest_json_document(subset_obj),
        "rows": len(rows),
        "clean_rows": len(clean),
        "perturbed_rows": len(perturbed),
        "execution_valid_rows": sum(bool(row.get("execution_valid")) for row in rows),
        "success": {
            "recorded_rows": len(success_rows),
            "successes": sum(bool(row.get("success")) for row in success_rows),
            "denominator": len(success_rows),
            "rate": (sum(bool(row.get("success")) for row in success_rows) / len(success_rows)) if success_rows else None,
        },
        "by_condition": {
            "clean": {"rows": len(clean), "success": _state_counts(clean, "success")},
            "perturbed": {"rows": len(perturbed), "success": _state_counts(perturbed, "success")},
        },
        "strict_state_counts": _state_counts(rows, "strict"),
        "strict20_state_counts": _state_counts(rows, "strict20"),
        "relaxed_state_counts": _state_counts(rows, "relaxed"),
        "weak_state_counts": _state_counts(rows, "weak"),
        "nc_not_run_invalid": {
            "nc": sum(str(row.get("status", "")).upper() == "NC" for row in rows),
            "not_run": sum(str(row.get("status", "")).lower() == "not_run" for row in rows),
            "invalid": sum(str(row.get("status", "")).lower() == "invalid" for row in rows),
        },
        "replay_receipt": replay_obj,
        "score_boundary": {
            "physical_trials": 0,
            "model_scores": 0,
            "official_score_imported": False,
            "native_vla_leaderboard": False,
        },
    }
    result["aggregation_sha256"] = digest_bytes(json.dumps(result, sort_keys=True).encode())
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--subset", type=Path, default=ROOT / "experiments/shared/codex-054-v2-paired-pilot-current-manifest/subset.json")
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = aggregate(results=args.results, subset=args.subset, replay=args.replay)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": result["status"], "rows": result["rows"], "out": str(args.out)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
