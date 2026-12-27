"""Aggregate Codex-093 independent checker rows into a score-free Diagnostic Card."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

PROTOCOL = "vla-diag-pi05-full-process-diagnostic-card-v1"
EXPERIMENT = "codex-094-pi05-full-process-diagnostic-card"
CHECKER_PROTOCOL = "vla-diag-pi05-independent-physical-checker-v1"
SCORE_BOUNDARY = {
    "official_score_imported": False,
    "vla_diag_score_emitted": False,
    "native_vla_leaderboard": False,
}


class CardError(ValueError):
    pass


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise CardError(message)


def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest(value: Any) -> str:
    return sha256(_canonical(value)).hexdigest()


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _load(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CardError(f"cannot load {path}: {exc}") from exc


def _rate(rows: list[Mapping[str, Any]], field: str) -> dict[str, Any]:
    values = [row.get("score", {}).get(field) for row in rows]
    observed = [value for value in values if isinstance(value, bool)]
    unique_values = []
    for value in values:
        if value not in unique_values:
            unique_values.append(value)
    state_counts = {str(value): sum(1 for actual in values if actual == value) for value in unique_values}
    if not observed:
        return {"successes": None, "denominator": 0, "rate": None, "status": "not_followed_or_unobserved", "state_counts": state_counts}
    successes = sum(observed)
    return {"successes": successes, "denominator": len(observed), "rate": successes / len(observed), "status": "observed", "state_counts": state_counts}


def _group(rows: list[Mapping[str, Any]], key: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for value in sorted({str(row.get(key)) for row in rows}):
        subset = [row for row in rows if str(row.get(key)) == value]
        out[value] = {
            "denominator": len(subset),
            "strict": _rate(subset, "strict"),
            "relaxed": _rate(subset, "relaxed"),
            "strict20": _rate(subset, "strict20"),
            "weak": _rate(subset, "weak"),
        }
    return out


def build_card(checker: Mapping[str, Any], admission: Mapping[str, Any] | None = None) -> dict[str, Any]:
    _need(checker.get("protocol") == CHECKER_PROTOCOL, "input is not Codex-093 checker output")
    _need(checker.get("physical_trials") == 0, "checker emitted physical trials")
    _need(checker.get("model_scores") == 0, "checker emitted model scores")
    _need(checker.get("official_score_imported") is False, "checker imported official score")
    _need(checker.get("sealed_holdout_touched") is False, "sealed task was touched")
    rows = checker.get("rows")
    _need(isinstance(rows, list) and rows, "checker rows missing")
    row_maps = [row for row in rows if isinstance(row, Mapping)]
    _need(len(row_maps) == len(rows), "checker row is not an object")
    _need(all(bool(row.get("terminal_state_exact")) for row in row_maps), "terminal parity is incomplete")
    # Reject archived first-hit receipts even if their final simulated state
    # was reproduced bit-for-bit. Parity is not proof of horizon coverage.
    for row in row_maps:
        _need(type(row.get("max_steps")) is int and row["max_steps"] >= 10 and
              row.get("trace_steps") == row["max_steps"], "missing fixed horizon (Codex 095)")
    official = _mapping(admission).get("observed_success") if admission else None
    card = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "source": {
            "checker_protocol": checker.get("protocol"),
            "checker_sha256": digest(checker),
            "admission_receipt_present": admission is not None,
            "official_observed_success_is_evidence_only": True,
        },
        "identity": {
            "model": "pi0.5",
            "experiment": "codex-063-v2-pi05-multisuite-full-process",
            "suites": sorted({str(row.get("suite")) for row in row_maps}),
            "conditions": sorted({str(row.get("condition")) for row in row_maps}),
        },
        "denominator": len(row_maps),
        "scores": {
            "strict": _rate(row_maps, "strict"),
            "strict20": _rate(row_maps, "strict20"),
            "relaxed": _rate(row_maps, "relaxed"),
            "weak": _rate(row_maps, "weak"),
        },
        "stratified": {
            "by_suite": _group(row_maps, "suite"),
            "by_condition": _group(row_maps, "condition"),
        },
        "official_evidence": {
            "observed_success": official,
            "score_is_not_imported": True,
            "source_admission_receipt": "Codex-063 admission_receipt.json" if admission else None,
        },
        "independent_gates": {
            "bddl_goal_parser": True,
            "finger_contact_monitor": True,
            "terminal_state_exact_rows": checker.get("terminal_state_exact_rows"),
            "terminal_state_exact": checker.get("terminal_state_exact_rows") == len(row_maps),
            "candidate_score_eligible": False,
            "status": "checker_complete_pending_common_admission",
            "pending": [
                "attach condition receipt with hidden labels and paired-clean hash",
                "run common Codex-090 normalizer / Codex-091 card admission",
                "keep official success evidence-only",
            ],
        },
        "rows": [
            {
                "variant_id": row.get("variant_id"),
                "paired_variant_id": row.get("paired_variant_id"),
                "suite": row.get("suite"),
                "condition": row.get("condition"),
                "task_name": row.get("task_name"),
                "goal_first": row.get("goal_first"),
                "first_grasp": row.get("first_grasp"),
                "scores": {
                    "strict": row.get("score", {}).get("strict"),
                    "strict20": row.get("score", {}).get("strict20"),
                    "relaxed": row.get("score", {}).get("relaxed"),
                    "weak": row.get("score", {}).get("weak"),
                },
                "terminal_state_exact": row.get("terminal_state_exact"),
                "semantics_sha256": digest(row.get("semantics", {})),
            }
            for row in row_maps
        ],
        "score_boundary": dict(SCORE_BOUNDARY),
        "physical_trials": 0,
        "model_scores": 0,
        "sealed_holdout_touched": False,
    }
    card["card_sha256"] = digest(card)
    return card


def validate_card(card: Mapping[str, Any]) -> bool:
    _need(card.get("protocol") == PROTOCOL, "protocol drift")
    _need(card.get("experiment") == EXPERIMENT, "experiment drift")
    _need(card.get("score_boundary") == SCORE_BOUNDARY, "score boundary drift")
    _need(card.get("physical_trials") == 0, "physical trials emitted")
    _need(card.get("model_scores") == 0, "model scores emitted")
    _need(card.get("sealed_holdout_touched") is False, "sealed state drift")
    _need(_mapping(card.get("independent_gates")).get("candidate_score_eligible") is False, "candidate score was admitted unexpectedly")
    _need(isinstance(card.get("card_sha256"), str), "card hash missing")
    expected = digest({key: value for key, value in card.items() if key != "card_sha256"})
    _need(card.get("card_sha256") == expected, "card hash drift")
    return True


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checker", type=Path, required=True)
    parser.add_argument("--admission", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    checker = _load(args.checker)
    admission = _load(args.admission) if args.admission else None
    card = build_card(checker, admission)
    validate_card(card)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(card, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": card["independent_gates"]["status"], "card_sha256": card["card_sha256"], "out": str(args.out)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
