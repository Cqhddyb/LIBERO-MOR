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


def _read_json(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise CardError(f"invalid JSON artifact: {path}") from exc


def _read_jsonl(path: Path) -> list[Mapping[str, Any]]:
    if not path.is_file():
        return []
    records: list[Mapping[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError as exc:
            raise CardError(f"invalid JSONL artifact {path}:{line_number}") from exc
        if isinstance(item, Mapping):
            records.append(item)
    return records


def load_run_artifacts(run_root: str | Path) -> dict[str, Any]:
    """Load the public ASPIRE/CaP run tree without importing policy code."""
    root = Path(run_root).expanduser().resolve()
    _need(root.is_dir(), f"ASPIRE run root missing: {root}")
    calls: list[dict[str, Any]] = []
    calls_root = root / "trace" / "calls"
    if calls_root.is_dir():
        for directory in sorted(item for item in calls_root.iterdir() if item.is_dir()):
            calls.append({
                "name": directory.name,
                "input_present": (directory / "input.json").is_file(),
                "output_present": (directory / "output.json").is_file(),
                "error_present": (directory / "error.json").is_file(),
            })
    return {
        "run_root": str(root),
        "events": _read_jsonl(root / "trace" / "events.jsonl"),
        "steps": _read_jsonl(root / "episode" / "steps.jsonl"),
        "model_turns": _read_jsonl(root / "trace" / "model" / "turns.jsonl"),
        "call_records": calls,
        "run": _read_json(root / "run.json") or {},
        "outcome": _read_json(root / "outcome.json") or {},
        "protocol_evidence": _read_json(root / "evaluation" / "protocol.json") or {},
        "program_result": _read_json(root / "source" / "program-result.json") or {},
        "manifest": _read_json(root / "manifest.json") or {},
    }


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


def _milliseconds(value: Any) -> float | int | None:
    if isinstance(value, bool):
        return None
    return value * 1000 if isinstance(value, (int, float)) else None


def _trace_summary(trace: Any) -> dict[str, Any]:
    events = _extract_events(trace)
    container = _mapping(trace)
    calls = container.get("call_records") if isinstance(container.get("call_records"), list) else []
    steps = container.get("steps") if isinstance(container.get("steps"), list) else []
    model_turns = container.get("model_turns") if isinstance(container.get("model_turns"), list) else []
    outcome = _mapping(container.get("outcome"))
    run = _mapping(container.get("run"))
    timing = _mapping(outcome.get("timing"))

    explicit_stage_tags = _unique_values(events, ("failure_stage", "stage_tag", "diagnostic_stage"))
    for value in _unique_values(events, ("stage",)):
        if value not in explicit_stage_tags:
            explicit_stage_tags.append(value)
    termination = outcome.get("termination_reason")
    if isinstance(termination, str) and termination.strip():
        tag = f"termination:{termination.strip()}"
        if tag not in explicit_stage_tags:
            explicit_stage_tags.append(tag)

    attempt_ids = _unique_values(events, ("attempt_id", "program_attempt_id", "try_id"))
    program_events = _count_events(events, ("program", "attempt", "worker_edit"))
    tool_events = _count_events(events, ("tool", "api_call", "tool_call"))
    action_events = _count_events(events, ("action", "trajectory", "execute_trajectory"))
    verification_events = _count_events(events, ("verification", "verify", "check"))
    recovery_events = _count_events(events, ("recovery", "recover", "retry", "replan", "fallback"))
    skill_events = _count_events(events, ("skill", "frozen_manifest", "skill_reuse"))
    completion_events = _count_events(events, ("done", "submit", "complete", "completion"))
    trace_present = bool(events or calls or steps or model_turns or run or outcome)

    wall_ms = _milliseconds(timing.get("wall_s"))
    if wall_ms is None:
        wall_ms = _milliseconds(outcome.get("wall_duration_s"))
    sim_ms = _milliseconds(outcome.get("simulator_duration_s"))
    if wall_ms is None:
        wall_ms = _first_numeric(trace, ("wall_clock_ms", "elapsed_ms", "duration_ms", "runtime_ms"))
    if sim_ms is None:
        sim_ms = _first_numeric(trace, ("sim_clock_ms", "simulation_clock_ms"))

    return {
        "trace_present": trace_present,
        "trace_event_count": len(events),
        "trace_span_count": len(calls),
        "episode_steps_observed": len(steps),
        "model_turns_observed": len(model_turns),
        "program_attempts_observed": len(attempt_ids) if attempt_ids else program_events,
        "tool_events_observed": max(tool_events, len(calls)),
        "action_events_observed": max(action_events, len(steps)),
        "verification_events_observed": verification_events,
        "recovery_events_observed": recovery_events,
        "skill_events_observed": skill_events if events else None,
        # A manifest, a prompt or the word 'skill' is not evidence of invocation.
        "declared_reused_skill_ids": sorted({e["skill_id"] for e in events
            if e.get("kind", e.get("event")) == "skill_reuse" and isinstance(e.get("skill_id"), str)
            and e["skill_id"].strip()}) if events else None,
        "frozen_skill_execution_verified": None,
        "completion_events_observed": completion_events,
        "explicit_stage_tags": explicit_stage_tags,
        "run_status": run.get("status"),
        "termination_reason": outcome.get("termination_reason"),
        "program_ok_declared": outcome.get("program_ok"),
        "task_success_declared": outcome.get("task_success"),
        "protocol_success_declared": outcome.get("protocol_success"),
        "steps_executed": outcome.get("steps_executed"),
        "wall_clock_ms": wall_ms,
        "sim_clock_ms": sim_ms,
        "policy_wait_ms": _first_numeric(trace, ("policy_wait_ms", "inference_wait_ms", "queue_wait_ms")),
        "timing_buckets": timing.get("buckets") if isinstance(timing.get("buckets"), Mapping) else {},
    }

def _derive_exposure_level(identity: Mapping[str, Any]) -> str:
    protocol = _string(identity.get("protocol"))
    phase = _string(identity.get("phase"))
    if phase == "playground" or "practice" in phase:
        return "playground"
    if phase == "exam" and protocol in {"direct", "zero-shot", "transfer"}:
        return "transfer_exam" if protocol == "transfer" else "exam"
    return "unknown"


def _condition_summary(receipt: Mapping[str, Any]) -> dict[str, Any]:
    condition = _mapping(receipt.get("condition"))
    return {
        "condition_id": condition.get("condition_id"),
        "paired_clean_id": condition.get("paired_clean_id"),
        "seed": condition.get("seed"),
        "hidden_from_policy": condition.get("hidden_from_policy"),
        "receipt_present": condition.get("present", bool(condition)) is True,
    }


def _gate_summary(receipt: Mapping[str, Any]) -> dict[str, Any]:
    gates = _mapping(receipt.get("independent_gates"))
    checker = _mapping(gates.get("physical_checker"))
    replay = _mapping(gates.get("cpu_no_render_replay"))
    candidate = (gates.get("candidate_score_eligible") is True and checker.get("passed") is True
                 and replay.get("passed") is True and checker.get("trace_sha256") is not None
                 and checker.get("trace_sha256") == replay.get("trace_sha256")
                 and _mapping(receipt.get("condition")).get("valid") is True)
    status = _string(receipt.get("status"))
    return {
        "normalizer_status": receipt.get("status"),
        "condition_receipt_present": _condition_summary(receipt)["receipt_present"],
        "physical_checker_passed": checker.get("passed") is True,
        "cpu_no_render_replay_passed": replay.get("passed") is True,
        "candidate_score_eligible": candidate and status == "ready_for_vla_diag_scoring",
        "score_is_still_not_emitted": True,
    }


def build_card(receipt: Mapping[str, Any], trace: Any | None = None, run_root: str | Path | None = None) -> dict[str, Any]:
    _need(receipt.get("receipt_sha256") == digest({k: v for k, v in receipt.items() if k != "receipt_sha256"}),
          "normalized receipt digest drift")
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
    if run_root is not None:
        run_artifacts = load_run_artifacts(run_root)
        if trace is None:
            trace = run_artifacts
        else:
            trace = {**run_artifacts, "external_trace": trace}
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
            "run_root_attached": run_root is not None,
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

    if exposure_level == "unknown":
        card["evidence_gates"]["candidate_score_eligible"] = False
        card["errors"].append("explicit Exam required")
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
    parser.add_argument("--run-root", type=Path, help="ASPIRE/CaP run artifact root")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)

    receipt = load_json(args.receipt)
    trace = load_json(args.trace) if args.trace else None
    card = build_card(receipt, trace, run_root=args.run_root)
    validate_card(card)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(card, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": card["scores"]["status"], "card_sha256": card["card_sha256"], "out": str(args.out)}, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
