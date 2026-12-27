"""Build a score-free RUA Diagnostic Card from a Codex-090 ASPIRE receipt.

This adapter is deliberately conservative.  It turns ASPIRE's execution and
provenance evidence into standardized process-level observations, but it never
converts the official ``done``/``success``/``score`` fields into VLA-Diag
labels.  Physical labels remain owned by the independent checker and replay
receipts consumed by Codex 090.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

PROTOCOL = "vla-diag-rua-roborsibench-aspire-diagnostic-card-v1"
EXPERIMENT = "codex-091-rua-aspire-diagnostic-card"
NORMALIZER_PROTOCOL = "vla-diag-rua-roborsibench-aspire-run-evidence-normalizer-v1"
SEALED_LIBERO_OBJECT_TASKS = frozenset({7, 8, 9})
EXPOSURE_LEVELS = frozenset({"playground", "exam", "transfer_exam", "unknown"})
SCORE_BOUNDARY = {
    "official_score_imported": False,
    "vla_diag_score_emitted": False,
    "native_vla_leaderboard": False,
}


class CardError(ValueError):
    """Raised when a diagnostic card would weaken an evidence boundary."""


def _canonical(value: Any) -> bytes:
    return json.dumps(
        value,
        allow_nan=False,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def digest(value: Any) -> str:
    raw = value if isinstance(value, bytes) else _canonical(value)
    return sha256(raw).hexdigest()


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise CardError(message)


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _string(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (str, int, float, bool)):
        return str(value).lower()
    return ""


def _walk(value: Any) -> Iterable[Mapping[str, Any]]:
    """Yield nested mapping nodes without interpreting their semantics."""
    if isinstance(value, Mapping):
        yield value
        for child in value.values():
            yield from _walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk(child)


def _extract_events(trace: Any) -> list[Mapping[str, Any]]:
    if isinstance(trace, list):
        return [item for item in trace if isinstance(item, Mapping)]
    if not isinstance(trace, Mapping):
        return []
    for key in ("events", "trace", "records", "steps", "episodes"):
        value = trace.get(key)
        if isinstance(value, list):
            return [item for item in value if isinstance(item, Mapping)]
    return []


def _event_text(event: Mapping[str, Any]) -> str:
    parts: list[str] = []
    for key, value in event.items():
        parts.append(str(key).lower())
        if isinstance(value, (str, int, float, bool)):
            parts.append(str(value).lower())
    return " ".join(parts)


def _event_kind(event: Mapping[str, Any]) -> str:
    for key in ("kind", "type", "event", "stage", "name"):
        value = event.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip().lower()
    return ""


def _count_events(events: Sequence[Mapping[str, Any]], needles: Sequence[str]) -> int:
    return sum(any(needle in _event_text(event) for needle in needles) for event in events)


def _unique_values(events: Sequence[Mapping[str, Any]], keys: Sequence[str]) -> list[str]:
    values: list[str] = []
    for event in events:
        for key in keys:
            value = event.get(key)
            if isinstance(value, str) and value.strip() and value.strip() not in values:
                values.append(value.strip())
    return values


def _first_numeric(value: Any, keys: Sequence[str]) -> float | int | None:
    wanted = {key.lower() for key in keys}
    for node in _walk(value):
        for key, item in node.items():
            if str(key).lower() not in wanted:
                continue
            if isinstance(item, bool):
                continue
            if isinstance(item, (int, float)):
                return item
    return None


def _trace_summary(trace: Any) -> dict[str, Any]:
    events = _extract_events(trace)
    explicit_stage_tags = _unique_values(events, ("failure_stage", "stage_tag", "diagnostic_stage"))
    stage_values = _unique_values(events, ("stage",))
    for value in stage_values:
        if value not in explicit_stage_tags:
            explicit_stage_tags.append(value)

    attempt_ids = _unique_values(events, ("attempt_id", "program_attempt_id", "try_id"))
    program_events = _count_events(events, ("program", "attempt", "worker_edit"))
    tool_events = _count_events(events, ("tool", "api_call", "tool_call"))
    action_events = _count_events(events, ("action", "trajectory", "execute_trajectory"))
    verification_events = _count_events(events, ("verification", "verify", "check"))
    recovery_events = _count_events(events, ("recovery", "recover", "retry", "replan", "fallback"))
    skill_events = _count_events(events, ("skill", "frozen_manifest", "skill_reuse"))
    completion_events = _count_events(events, ("done", "submit", "complete", "completion"))

    return {
        "trace_present": bool(events),
        "trace_event_count": len(events),
        "program_attempts_observed": len(attempt_ids) if attempt_ids else program_events,
        "tool_events_observed": tool_events,
        "action_events_observed": action_events,
        "verification_events_observed": verification_events,
        "recovery_events_observed": recovery_events,
        "skill_events_observed": skill_events,
        "completion_events_observed": completion_events,
        "explicit_stage_tags": explicit_stage_tags,
        "wall_clock_ms": _first_numeric(trace, ("wall_clock_ms", "elapsed_ms", "duration_ms", "runtime_ms")),
        "sim_clock_ms": _first_numeric(trace, ("sim_clock_ms", "simulation_clock_ms")),
        "policy_wait_ms": _first_numeric(trace, ("policy_wait_ms", "inference_wait_ms", "queue_wait_ms")),
    }


def _derive_exposure_level(identity: Mapping[str, Any]) -> str:
    protocol = _string(identity.get("protocol"))
    phase = _string(identity.get("phase"))
    if protocol == "transfer" or "transfer" in phase:
        return "transfer_exam"
    if phase == "playground" or "practice" in phase:
        return "playground"
    if phase == "exam":
        return "exam"
    return "unknown"


def _condition_summary(receipt: Mapping[str, Any]) -> dict[str, Any]:
    condition = _mapping(receipt.get("condition"))
    return {
        "condition_id": condition.get("condition_id"),
        "paired_clean_id": condition.get("paired_clean_id"),
        "seed": condition.get("seed"),
        "hidden_from_policy": condition.get("hidden_from_policy"),
        "receipt_present": bool(condition),
    }


def _gate_summary(receipt: Mapping[str, Any]) -> dict[str, Any]:
    gates = _mapping(receipt.get("independent_gates"))
    checker = _mapping(gates.get("physical_checker"))
    replay = _mapping(gates.get("cpu_no_render_replay"))
    candidate = bool(gates.get("candidate_score_eligible"))
    status = _string(receipt.get("status"))
    return {
        "normalizer_status": receipt.get("status"),
        "condition_receipt_present": bool(receipt.get("condition")),
        "physical_checker_passed": checker.get("passed") is True,
        "cpu_no_render_replay_passed": replay.get("passed") is True,
        "candidate_score_eligible": candidate and status == "ready_for_vla_diag_scoring",
        "score_is_still_not_emitted": True,
    }


def build_card(receipt: Mapping[str, Any], trace: Any | None = None) -> dict[str, Any]:
    _need(receipt.get("protocol") == NORMALIZER_PROTOCOL, "input is not a Codex-090 ASPIRE receipt")
    _need(receipt.get("score_boundary") == SCORE_BOUNDARY, "input score boundary drift")
    _need(receipt.get("physical_trials") == 0, "input receipt already emitted physical trials")
    _need(receipt.get("model_scores") == 0, "input receipt already emitted model scores")
    _need(receipt.get("sealed_holdout_touched") is not True, "sealed holdout was touched")

    identity = _mapping(receipt.get("run_identity"))
    exposure_level = _derive_exposure_level(identity)
    _need(exposure_level in EXPOSURE_LEVELS, "invalid exposure level")

    official = _mapping(receipt.get("official_evidence"))
    declarations = _mapping(official.get("official_declarations"))
    usage = _mapping(official.get("model_usage"))
    trace_summary = _trace_summary(trace)
    condition = _condition_summary(receipt)
    gates = _gate_summary(receipt)

    # A diagnostic card may expose process observations, but it never emits a
    # strict/relaxed/weak label.  The downstream independent checker owns those.
    card = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "source_receipt": {
            "receipt_sha256": receipt.get("receipt_sha256"),
            "normalizer_status": receipt.get("status"),
        },
        "identity": {
            "protocol": identity.get("protocol"),
            "phase": identity.get("phase"),
            "scene": identity.get("scene"),
            "target": identity.get("target"),
            "seed": identity.get("seed"),
            "exposure_level": exposure_level,
        },
        "condition": condition,
        "evidence_gates": gates,
        "official_evidence": {
            "official_success_declared": declarations.get("official_success_declared") is True,
            "official_score_present": declarations.get("official_score_present") is True,
            "model_usage_present": bool(usage),
            "score_is_evidence_only": True,
        },
        "process_observations": trace_summary,
        "diagnosis_boundary": {
            "observed_stage_tags_only": True,
            "causal_architecture_claim_admitted": False,
            "training_exposure_gap_claim_admitted": False,
            "requires_paired_exposure_and_equal_budget": True,
        },
        "scores": {
            "strict": None,
            "strict20": None,
            "relaxed": None,
            "weak": None,
            "status": "not_emitted",
        },
        "score_boundary": dict(SCORE_BOUNDARY),
        "physical_trials": 0,
        "model_scores": 0,
        "sealed_holdout_touched": False,
        "errors": [],
    }

    if exposure_level == "playground":
        card["evidence_gates"]["candidate_score_eligible"] = False
        card["errors"].append("Playground is exposure evidence, never a score-eligible exam")
    if not trace_summary["trace_present"]:
        card["errors"].append("process trace missing; process metrics remain unobserved")
    if not condition["receipt_present"]:
        card["errors"].append("host condition receipt missing")

    card["card_sha256"] = digest(card)
    return card


def validate_card(card: Mapping[str, Any]) -> bool:
    _need(card.get("protocol") == PROTOCOL, "protocol drift")
    _need(card.get("experiment") == EXPERIMENT, "experiment drift")
    _need(card.get("score_boundary") == SCORE_BOUNDARY, "score boundary drift")
    _need(card.get("physical_trials") == 0, "card emitted physical trials")
    _need(card.get("model_scores") == 0, "card emitted model scores")
    _need(card.get("sealed_holdout_touched") is False, "sealed holdout state drift")
    scores = _mapping(card.get("scores"))
    _need(all(scores.get(key) is None for key in ("strict", "strict20", "relaxed", "weak")), "card emitted a score")
    _need(scores.get("status") == "not_emitted", "score status drift")
    observed = card.get("card_sha256")
    _need(isinstance(observed, str), "card_sha256 missing")
    expected = digest({key: value for key, value in card.items() if key != "card_sha256"})
    _need(observed == expected, "card digest drift")
    return True


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--trace", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)

    receipt = load_json(args.receipt)
    trace = load_json(args.trace) if args.trace else None
    card = build_card(receipt, trace)
    validate_card(card)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(card, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": card["scores"]["status"], "card_sha256": card["card_sha256"], "out": str(args.out)}, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
