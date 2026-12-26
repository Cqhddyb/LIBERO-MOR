"""Classify equal-budget repair outcomes without collapsing mixed cases.

This module implements the operational D0/D1/D2 rubric in
``BENCHMARK_V2_1_CAPABILITY_SPEC.md``.  It is deliberately separate from the
rollout runner: an outcome is admissible only when its clean/control/repair
scores, exposure provenance, train/eval disjointness and equal budget are all
bound by hashes.  The classifier never imports an official benchmark score.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

PROTOCOL = "vla-diag-repair-depth-classifier-v1"
EXPERIMENT = "codex-085-repair-depth-classifier"
SPEC_SOURCE = "BENCHMARK_V2_1_CAPABILITY_SPEC.md"
SEALED_LIBERO_OBJECT_TASKS = frozenset({7, 8, 9})
BOUNDARY_TOLERANCE = 1e-12
SCORE_BOUNDARY = {
    "physical_trials": 0,
    "model_scores": 0,
    "official_score_imported": False,
    "native_vla_leaderboard": False,
}


class RepairClassifierError(ValueError):
    """Raised when a repair outcome is not admissible for classification."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise RepairClassifierError(message)


def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(value: Any) -> str:
    raw = value if isinstance(value, bytes) else _canonical(value)
    return sha256(raw).hexdigest()


def _token(value: Any, field: str) -> str:
    _need(isinstance(value, str) and value == value.strip() and value, f"{field} must be a non-empty string")
    return value


def _score(value: Any, field: str) -> float:
    _need(isinstance(value, (int, float)) and not isinstance(value, bool), f"{field} must be numeric")
    value = float(value)
    _need(0.0 <= value <= 1.0, f"{field} must be in [0, 1]")
    return value


def _sha(value: Any, field: str) -> str:
    value = _token(value, field)
    _need(len(value) == 64 and all(ch in "0123456789abcdef" for ch in value.lower()), f"{field} must be a SHA-256 digest")
    return value


def normalized_recovery(*, sr: float, sr_ctrl: float, sr_clean: float, field: str) -> float:
    denominator = sr_clean - sr_ctrl
    _need(denominator > 0.0, f"{field}: clean SR must exceed Stage 1-Ctrl SR")
    return (sr - sr_ctrl) / denominator


def classify_repair_outcome(outcome: Mapping[str, Any]) -> dict[str, Any]:
    """Validate one outcome and return its normalized recovery/classification."""
    outcome_id = _token(outcome.get("outcome_id"), "outcome_id")
    for field in ("model_id", "capability_id", "pair_id", "exposure_ledger_sha256", "budget_hash", "train_eval_split_sha256"):
        _token(outcome.get(field), field)
    _sha(outcome.get("exposure_ledger_sha256"), "exposure_ledger_sha256")
    _sha(outcome.get("budget_hash"), "budget_hash")
    _sha(outcome.get("train_eval_split_sha256"), "train_eval_split_sha256")
    for field in ("sr_clean", "sr_s1_ctrl", "sr_s2", "sr_s3"):
        _score(outcome.get(field), field)
    clean_drop_pp = outcome.get("clean_drop_pp")
    _need(isinstance(clean_drop_pp, (int, float)) and not isinstance(clean_drop_pp, bool), "clean_drop_pp must be numeric")
    clean_drop_pp = float(clean_drop_pp)
    _need(0.0 <= clean_drop_pp <= 100.0, "clean_drop_pp must be in [0, 100]")
    _need(outcome.get("equal_training_exposure") is True, "equal_training_exposure must be true")
    _need(outcome.get("train_eval_disjoint") is True, "train_eval_disjoint must be true")
    _need(outcome.get("condition_hidden_from_policy") is True, "condition label must be hidden")
    trial_count = outcome.get("trial_count", 0)
    _need(type(trial_count) is int and trial_count >= 0, "trial_count must be a non-negative integer")
    if outcome.get("task_suite") == "libero_object":
        task_id = outcome.get("task_id")
        _need(task_id not in SEALED_LIBERO_OBJECT_TASKS, "sealed libero_object task 7-9 is forbidden")

    sr_clean = float(outcome["sr_clean"])
    sr_ctrl = float(outcome["sr_s1_ctrl"])
    r_s2 = normalized_recovery(sr=float(outcome["sr_s2"]), sr_ctrl=sr_ctrl, sr_clean=sr_clean, field="R_S2")
    r_s3 = normalized_recovery(sr=float(outcome["sr_s3"]), sr_ctrl=sr_ctrl, sr_clean=sr_clean, field="R_S3")
    r_eng = None
    if outcome.get("sr_engineering") is not None:
        sr_engineering = _score(outcome["sr_engineering"], "sr_engineering")
        r_eng = normalized_recovery(sr=sr_engineering, sr_ctrl=sr_ctrl, sr_clean=sr_clean, field="R_eng")

    if r_eng is not None and r_eng >= 0.70:
        verdict = "Interface-Fixable"
        rationale = "inference-side repair closes at least 70% of the normalized gap"
    elif r_s2 >= 0.70 - BOUNDARY_TOLERANCE and clean_drop_pp <= 5.0:
        verdict = "D0_Surface_DR_Gap"
        rationale = "standard target-environment DR closes at least 70% with clean retention"
    elif r_s2 < 0.70 - BOUNDARY_TOLERANCE and r_s3 >= 0.70 - BOUNDARY_TOLERANCE and clean_drop_pp <= 5.0:
        verdict = "D1_Data-Recoverable_Gap"
        rationale = "benchmark-matched equal-budget FT closes at least 70% while retaining clean SR"
    elif 0.50 - BOUNDARY_TOLERANCE <= r_s3 < 0.70 - BOUNDARY_TOLERANCE and clean_drop_pp <= 5.0:
        verdict = "Partial_Recovery"
        rationale = "equal-budget repair lands in the explicit mixed zone [0.50, 0.70)"
    elif r_s3 < 0.50 - BOUNDARY_TOLERANCE or clean_drop_pp > 5.0:
        verdict = "D2_Intrinsic_Model_Hard_Boundary"
        rationale = "equal-budget repair remains below 0.50 or clean retention drops by more than 5 pp"
    else:
        verdict = "Unresolved"
        rationale = "outcome does not satisfy any registered depth rule"

    return {
        "outcome_id": outcome_id,
        "model_id": outcome["model_id"],
        "capability_id": outcome["capability_id"],
        "pair_id": outcome["pair_id"],
        "r_s2": r_s2,
        "r_s3": r_s3,
        "r_eng": r_eng,
        "clean_drop_pp": clean_drop_pp,
        "verdict": verdict,
        "rationale": rationale,
        "equal_training_exposure": True,
        "train_eval_disjoint": True,
        "trial_count": trial_count,
        "score_fields_are_vla_diag_owned": True,
    }


def build_report(outcomes: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    _need(isinstance(outcomes, Sequence) and not isinstance(outcomes, (str, bytes)), "outcomes must be a sequence")
    ids: set[str] = set()
    classifications: list[dict[str, Any]] = []
    for outcome in outcomes:
        classification = classify_repair_outcome(outcome)
        _need(classification["outcome_id"] not in ids, f"duplicate outcome_id: {classification['outcome_id']}")
        ids.add(classification["outcome_id"])
        classifications.append(classification)
    counts: dict[str, int] = {}
    for row in classifications:
        counts[row["verdict"]] = counts.get(row["verdict"], 0) + 1
    body: dict[str, Any] = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "spec_source": SPEC_SOURCE,
        "rubric": {
            "interface_fixable_r_eng_min": 0.70,
            "d0_r_s2_min": 0.70,
            "d1_r_s2_max_exclusive": 0.70,
            "d1_r_s3_min": 0.70,
            "partial_r_s3_min": 0.50,
            "partial_r_s3_max_exclusive": 0.70,
            "d2_r_s3_max_exclusive": 0.50,
            "clean_drop_redline_pp": 5.0,
        },
        "outcome_count": len(classifications),
        "class_counts": counts,
        "outcomes": classifications,
        "architecture_vs_exposure_claim_allowed": False,
        "claim_note": "A verdict is a registered repair classification, not a standalone architecture proof; exposure ledger, matched held-out pair and equal-budget provenance remain required.",
        "score_boundary": dict(SCORE_BOUNDARY),
        "physical_trials": sum(row["trial_count"] for row in classifications),
        "model_scores": 0,
        "official_score_imported": False,
        "sealed_holdout_touched": False,
        "status": "classified_score_free" if classifications else "contract_only",
    }
    body["report_sha256"] = digest(body)
    return body


def validate_report(report: Mapping[str, Any]) -> bool:
    _need(report.get("protocol") == PROTOCOL, "report protocol drift")
    _need(report.get("experiment") == EXPERIMENT, "report experiment drift")
    _need(report.get("score_boundary") == SCORE_BOUNDARY, "score boundary drift")
    _need(report.get("official_score_imported") is False, "official score imported")
    _need(report.get("sealed_holdout_touched") is False, "sealed holdout touched")
    _need(report.get("architecture_vs_exposure_claim_allowed") is False, "architecture claim cannot be unlocked by classifier alone")
    observed = report.get("report_sha256")
    _need(isinstance(observed, str), "report_sha256 missing")
    _need(observed == digest({key: value for key, value in report.items() if key != "report_sha256"}), "report digest drift")
    return True


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise RepairClassifierError(f"cannot read JSON: {path}: {exc}") from exc


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outcomes", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.outcomes is None:
        outcomes: list[Mapping[str, Any]] = []
    else:
        raw = _read_json(args.outcomes)
        outcomes = raw.get("outcomes") if isinstance(raw, Mapping) else raw
        _need(isinstance(outcomes, list), "outcomes JSON must be a list or object with outcomes")
    report = build_report(outcomes)
    validate_report(report)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "outcome_count": report["outcome_count"], "out": str(args.out)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
