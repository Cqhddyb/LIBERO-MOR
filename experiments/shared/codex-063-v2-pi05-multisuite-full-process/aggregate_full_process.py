"""Aggregate Codex 063 without collapsing explicit non-results."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Mapping

EXPECTED_SUITES = ("libero_spatial", "libero_object", "libero_goal", "libero_10")
EXPECTED_OPERATORS = ("motion_blur", "paraphrase", "proprio_sensor_noise", "action_delay", "object_dynamics")
FAMILIES = {
    "motion_blur": "visual",
    "paraphrase": "language",
    "proprio_sensor_noise": "proprioception",
    "action_delay": "action_execution",
    "object_dynamics": "environment",
}
EXPECTED_ROWS = 24


def digest_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def digest_json_document(value: Any) -> str:
    canonical = json.dumps(value, indent=2, ensure_ascii=True, sort_keys=False) + "\n"
    return digest_bytes(canonical.encode("utf-8"))


def _need(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def _read_jsonl(path: Path) -> tuple[list[dict[str, Any]], bytes]:
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    _need(all(isinstance(row, dict) for row in rows), "all result rows must be objects")
    return rows, raw


def _kind(row: Mapping[str, Any]) -> str | None:
    value = row.get("kind", row.get("perturbation"))
    if value is None and isinstance(row.get("active_task_variant"), Mapping):
        value = row["active_task_variant"].get("kind")
    if isinstance(value, Mapping):
        for key in ("type", "kind", "name"):
            if value.get(key) is not None:
                return str(value[key])
        return None
    return None if value is None else str(value)


def _cell(row: Mapping[str, Any]) -> tuple[str, int, int, int]:
    key = row.get("pairing_key")
    if isinstance(key, Mapping):
        return (str(key["suite"]), int(key["task_id"]), int(key["seed_index"]), int(key["init_state_id"]))
    return (str(row["suite"]), int(row["task_id"]), int(row["seed_index"]), int(row["init_state_id"]))


def _counts(rows: list[dict[str, Any]], field: str) -> dict[str, int]:
    result: dict[str, int] = {}
    for row in rows:
        value = row.get(field)
        key = "not_recorded" if value is None else str(value).lower()
        result[key] = result.get(key, 0) + 1
    return dict(sorted(result.items()))


def aggregate(*, results: Path, subset: Path, replay: Path | None = None) -> dict[str, Any]:
    subset_obj = json.loads(subset.read_text(encoding="utf-8"))
    _need(subset_obj.get("schema_version") == "vla-diag-v2-full-process-paired-subset-v1", "Codex 063 subset schema required")
    selection = subset_obj.get("selection", {})
    _need(selection.get("expected_rollouts") == EXPECTED_ROWS, "frozen denominator drift")
    _need(tuple(selection.get("operators", ())) == EXPECTED_OPERATORS, "operator contract drift")
    expected_variant_ids = {str(value) for value in subset_obj.get("variant_ids", [])}
    _need(len(expected_variant_ids) == len(EXPECTED_SUITES) * len(EXPECTED_OPERATORS), "subset variant denominator drift")
    rows, results_raw = _read_jsonl(results)
    _need(len(rows) == EXPECTED_ROWS, f"expected {EXPECTED_ROWS} rows, got {len(rows)}")
    clean = [row for row in rows if row.get("condition") == "clean"]
    perturbed = [row for row in rows if row.get("condition") == "perturbed"]
    _need(len(clean) == 4 and len(perturbed) == 20, "expected 4 clean + 20 perturbed rows")
    _need(all(bool(row.get("execution_valid")) for row in rows), "all rows must be execution_valid")
    _need(not any(str(row.get("suite")) == "libero_object" and int(row.get("task_id", -1)) in {7, 8, 9} for row in rows), "sealed libero_object task touched")

    clean_keys = {(str(row.get("suite")), int(row.get("task_id", -1)), int(row.get("seed_index", -1))) for row in clean}
    _need(clean_keys == {(suite, 0, 0) for suite in EXPECTED_SUITES}, "clean suite cells drift")
    pairs = {(str(row.get("suite")), _kind(row)) for row in perturbed}
    _need(pairs == {(suite, operator) for suite in EXPECTED_SUITES for operator in EXPECTED_OPERATORS}, "suite/operator cells drift")
    observed_variant_ids = [str(row.get("paired_variant_id", row.get("variant_id", ""))) for row in perturbed]
    _need(set(observed_variant_ids) == expected_variant_ids and len(observed_variant_ids) == len(set(observed_variant_ids)), "perturbed variant IDs drift")
    clean_variant_ids = {str(row.get("paired_variant_id", row.get("variant_id", ""))) for row in clean}
    _need(clean_variant_ids <= expected_variant_ids, "clean control is not paired to a frozen variant")

    replay_obj = None
    if replay is not None:
        replay_obj = json.loads(replay.read_text(encoding="utf-8"))
        _need(replay_obj.get("mismatch_count") == 0 and replay_obj.get("terminal_state_exact") and replay_obj.get("success_exact"), "CPU replay receipt does not pass exactness gates")

    by_family: dict[str, Any] = {}
    for operator, family in FAMILIES.items():
        group = [row for row in perturbed if _kind(row) == operator]
        by_family[family] = {
            "operator": operator,
            "rows": len(group),
            "success": _counts(group, "success"),
            "strict": _counts(group, "strict"),
            "strict20": _counts(group, "strict20"),
            "relaxed": _counts(group, "relaxed"),
            "weak": _counts(group, "weak"),
        }

    success_rows = [row for row in rows if isinstance(row.get("success"), bool)]
    result = {
        "protocol": "vla-diag-v2-pi05-multisuite-full-process-v1",
        "status": "admitted" if replay_obj is not None else "awaiting_replay",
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
        "by_family": by_family,
        "by_condition": {"clean": _counts(clean, "success"), "perturbed": _counts(perturbed, "success")},
        "strict_state_counts": _counts(rows, "strict"),
        "strict20_state_counts": _counts(rows, "strict20"),
        "relaxed_state_counts": _counts(rows, "relaxed"),
        "weak_state_counts": _counts(rows, "weak"),
        "results_sha256": digest_bytes(results_raw),
        "subset_sha256": digest_json_document(subset_obj),
        "replay_receipt": replay_obj,
        "score_boundary": {"physical_trials": 0, "model_scores": 0, "official_score_imported": False, "native_vla_leaderboard": False},
    }
    result["aggregation_sha256"] = digest_bytes(json.dumps(result, sort_keys=True).encode("utf-8"))
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--subset", type=Path, required=True)
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = aggregate(results=args.results, subset=args.subset, replay=args.replay)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": result["status"], "rows": result["rows"], "out": str(args.out)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
