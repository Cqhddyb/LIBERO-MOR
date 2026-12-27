"""Build a score-free method-level API ledger for a RoboRSIBench/ASPIRE run.

The ledger makes the documented RUA boundary observable without importing or
executing the policy. It counts explicit API method names from ASPIRE trace
artifacts and keeps call spans, event names, model turns, and model-usage
reports separate so the benchmark never double-counts or turns an official
result into a VLA-Diag score.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from typing import Any, Iterable, Mapping, Sequence

PROTOCOL = "vla-diag-rua-roborsibench-aspire-api-ledger-v1"
EXPERIMENT = "codex-092-rua-aspire-api-ledger"
NORMALIZER_PROTOCOL = "vla-diag-rua-roborsibench-aspire-run-evidence-normalizer-v1"
SEALED_LIBERO_OBJECT_TASKS = frozenset({7, 8, 9})
SCORE_BOUNDARY = {
    "official_score_imported": False,
    "vla_diag_score_emitted": False,
    "native_vla_leaderboard": False,
}

KNOWN_METHODS = (
    "api.read",
    "api.action",
    "api.robot.plan_ee",
    "api.robot.plan_motion",
    "api.model.open",
    "api.model.coding",
    "api.model.call",
    "api.model.request",
    "api.model.request.attempt",
    "api.policy.record",
    "api.request.status",
    "api.done",
    "api.give_up",
    "api.reset",
    "api.finish",
    "api.submit",
)


class LedgerError(ValueError):
    """Raised when a ledger cannot be built without weakening a boundary."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise LedgerError(message)


def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(value: Any) -> str:
    return sha256(_canonical(value)).hexdigest()


def file_digest(path: Path) -> str:
    h = sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise LedgerError(f"cannot read JSON artifact {path}: {exc}") from exc


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line_number, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not raw.strip():
            continue
        try:
            value = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise LedgerError(f"invalid JSONL at {path}:{line_number}: {exc}") from exc
        if isinstance(value, Mapping):
            rows.append(dict(value))
    return rows


def _walk(value: Any) -> Iterable[Any]:
    yield value
    if isinstance(value, Mapping):
        for child in value.values():
            yield from _walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk(child)


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _relative(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def _load_run_tree(root: Path) -> dict[str, Any]:
    root = root.expanduser().resolve()
    _need(root.is_dir(), f"ASPIRE run root missing: {root}")
    calls: list[dict[str, Any]] = []
    calls_root = root / "trace" / "calls"
    if calls_root.is_dir():
        for directory in sorted(item for item in calls_root.iterdir() if item.is_dir()):
            record: dict[str, Any] = {"name": directory.name, "relative_path": _relative(directory, root)}
            for filename in ("input.json", "output.json", "metadata.json", "receipt.json"):
                path = directory / filename
                if path.is_file():
                    record[filename[:-5]] = _read_json(path)
                    record[f"{filename[:-5]}_sha256"] = file_digest(path)
            calls.append(record)
    model_usage_path = root / "model-usage.json"
    return {
        "root": str(root),
        "events": _read_jsonl(root / "trace" / "events.jsonl"),
        "calls": calls,
        "model_turns": _read_jsonl(root / "trace" / "model" / "turns.jsonl"),
        "steps": _read_jsonl(root / "episode" / "steps.jsonl"),
        "run": _read_json(root / "run.json") if (root / "run.json").is_file() else {},
        "outcome": _read_json(root / "outcome.json") if (root / "outcome.json").is_file() else {},
        "protocol": _read_json(root / "evaluation" / "protocol.json")
        if (root / "evaluation" / "protocol.json").is_file() else {},
        "model_usage": _read_json(model_usage_path) if model_usage_path.is_file() else None,
        "model_usage_present": model_usage_path.is_file(),
    }


def _normalize_method(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip().lower()
    if not text:
        return None
    text = re.sub(r"\(.*?\)$", "", text)
    text = re.sub(r"^(?:call|method|tool|api)[:/ ]+", "", text)
    text = text.replace("\\", "/").replace("-", "_")
    text = text.replace("/", ".")
    text = re.sub(r"\.+", ".", text).strip(".")
    aliases = {
        "read": "api.read",
        "action": "api.action",
        "robot.plan_ee": "api.robot.plan_ee",
        "robot.plan_motion": "api.robot.plan_motion",
        "model.open": "api.model.open",
        "model.coding": "api.model.coding",
        "model.call": "api.model.call",
        "model.request": "api.model.request",
        "model.request.attempt": "api.model.request.attempt",
        "policy.record": "api.policy.record",
        "request.status": "api.request.status",
        "done": "api.done",
        "give_up": "api.give_up",
        "reset": "api.reset",
        "finish": "api.finish",
        "submit": "api.submit",
    }
    if text in aliases:
        return aliases[text]
    if text.startswith("api."):
        candidate = text
    else:
        candidate = f"api.{text}"
    # Call-span directory names often look like call-000001-api_action.
    candidate = candidate.replace("_", ".")
    if candidate in KNOWN_METHODS:
        return candidate
    compact = text.replace("-", "_").replace(".", "_")
    for method in sorted(KNOWN_METHODS, key=len, reverse=True):
        tail = method.replace(".", "_")
        if compact.endswith(tail):
            return method
    return None


def _methods_in_record(record: Any) -> list[str]:
    """Extract explicit method names once per record, never infer from a score."""
    found: list[str] = []
    for value in _walk(record):
        if isinstance(value, str):
            method = _normalize_method(value)
            if method and method not in found:
                found.append(method)
    # Generic event categories are deliberately not promoted to API methods.
    return found


def _count_records(records: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    counts = {method: 0 for method in KNOWN_METHODS}
    for record in records:
        for method in _methods_in_record(record):
            counts[method] += 1
    return {key: value for key, value in counts.items() if value}


def _count_call_spans(calls: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    counts = {method: 0 for method in KNOWN_METHODS}
    for record in calls:
        methods = _methods_in_record(record.get("name"))
        for key in ("input", "output", "metadata", "receipt"):
            methods.extend(_methods_in_record(record.get(key)))
        for method in dict.fromkeys(methods):
            counts[method] += 1
    return {key: value for key, value in counts.items() if value}


def _usage_method_counts(value: Any) -> dict[str, int]:
    counts = {method: 0 for method in KNOWN_METHODS}
    for item in _walk(value):
        if isinstance(item, Mapping):
            methods: list[str] = []
            for key in ("method", "name", "operation", "source", "kind"):
                method = _normalize_method(item.get(key))
                if method:
                    methods.append(method)
            for method in dict.fromkeys(methods):
                counts[method] += 1
    return {key: value for key, value in counts.items() if value}


def _usage_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        return {"present": False, "sources": [], "method_counts": {}, "shape_sha256": None}
    by_source = value.get("by_source")
    sources = sorted(str(key) for key in by_source) if isinstance(by_source, Mapping) else []
    return {
        "present": True,
        "sources": sources,
        "gateway_present": "gateway" in sources,
        "policy_present": "policy" in sources,
        "method_counts": _usage_method_counts(value),
        "shape_sha256": digest(value),
        "double_counting_guard": "usage_report_is_evidence_only_and_not_added_to_trace_counts",
    }


def _primary_counts(*, event_counts: Mapping[str, int], call_counts: Mapping[str, int]) -> dict[str, Any]:
    if call_counts:
        return {
            "source": "trace_call_spans",
            "counts": dict(call_counts),
            "fallback_event_counts": dict(event_counts),
        }
    if event_counts:
        return {"source": "trace_events", "counts": dict(event_counts), "fallback_event_counts": {}}
    return {"source": "unobserved", "counts": {}, "fallback_event_counts": {}}


def _identity(receipt: Mapping[str, Any]) -> dict[str, Any]:
    identity = _mapping(receipt.get("run_identity"))
    return {
        "protocol": identity.get("protocol"),
        "phase": identity.get("phase"),
        "scene": identity.get("scene"),
        "target": identity.get("target"),
        "seed": identity.get("seed"),
        "exposure_level": (
            "transfer_exam" if identity.get("protocol") == "transfer"
            else "playground" if identity.get("phase") == "playground"
            else "exam" if identity.get("phase") == "exam"
            else "unknown"
        ),
    }


def build_ledger(receipt: Mapping[str, Any], run: Mapping[str, Any] | None = None) -> dict[str, Any]:
    _need(receipt.get("protocol") == NORMALIZER_PROTOCOL, "input is not a Codex-090 normalized receipt")
    boundary = _mapping(receipt.get("score_boundary"))
    _need(boundary.get("official_score_imported") is False, "official score import boundary drift")
    _need(receipt.get("physical_trials") == 0, "input receipt already emitted physical trials")
    _need(receipt.get("model_scores") == 0, "input receipt already emitted model scores")
    _need(receipt.get("sealed_holdout_touched") is False, "sealed holdout was touched")
    run = run or {}
    events = [item for item in run.get("events", []) if isinstance(item, Mapping)]
    calls = [item for item in run.get("calls", []) if isinstance(item, Mapping)]
    turns = [item for item in run.get("model_turns", []) if isinstance(item, Mapping)]
    steps = [item for item in run.get("steps", []) if isinstance(item, Mapping)]
    event_counts = _count_records(events)
    call_counts = _count_call_spans(calls)
    usage = _usage_summary(run.get("model_usage"))
    ledger = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "source": {
            "normalizer_protocol": receipt.get("protocol"),
            "receipt_sha256": receipt.get("receipt_sha256"),
            "run_root": run.get("root"),
        },
        "identity": _identity(receipt),
        "trace_coverage": {
            "trace_present": bool(events or calls or turns or steps or run.get("run") or run.get("outcome")),
            "events_observed": len(events),
            "call_spans_observed": len(calls),
            "model_turns_observed": len(turns),
            "episode_steps_observed": len(steps),
            "model_usage_present": usage["present"],
        },
        "api_method_ledger": {
            "known_methods": list(KNOWN_METHODS),
            "primary": _primary_counts(event_counts=event_counts, call_counts=call_counts),
            "from_trace_events": event_counts,
            "from_call_spans": call_counts,
            "from_model_usage": usage["method_counts"],
            "method_sources_are_separate": True,
        },
        "model_usage_evidence": usage,
        "process_signals": {
            "program_record_calls": event_counts.get("api.policy.record", 0),
            "model_gateway_calls": sum(event_counts.get(key, 0) for key in ("api.model.open", "api.model.coding", "api.model.call")),
            "external_policy_request_calls": sum(event_counts.get(key, 0) for key in ("api.model.request", "api.model.request.attempt")),
            "action_calls": event_counts.get("api.action", 0),
            "verification_records": sum(
                1 for item in events
                if any(isinstance(item.get(key), str) and "verif" in item[key].lower() for key in ("kind", "event", "name", "category"))
            ),
            "recovery_signals": sum(
                1 for item in events
                if any(isinstance(item.get(key), str) and any(token in item[key].lower() for token in ("retry", "recover", "replan", "fallback")) for key in ("kind", "event", "name", "category"))
            ),
        },
        "score_boundary": dict(SCORE_BOUNDARY),
        "physical_trials": 0,
        "model_scores": 0,
        "sealed_holdout_touched": False,
        "scores": {
            "strict": None,
            "strict20": None,
            "relaxed": None,
            "weak": None,
            "status": "not_emitted",
            "owner": "independent VLA-Diag physical checker and CPU/no-render replay",
        },
    }
    ledger["ledger_sha256"] = digest(ledger)
    return ledger


def validate_ledger(ledger: Mapping[str, Any]) -> bool:
    _need(ledger.get("protocol") == PROTOCOL, "protocol drift")
    _need(ledger.get("experiment") == EXPERIMENT, "experiment drift")
    _need(ledger.get("score_boundary") == SCORE_BOUNDARY, "score boundary drift")
    _need(ledger.get("physical_trials") == 0, "physical trials emitted")
    _need(ledger.get("model_scores") == 0, "model scores emitted")
    _need(ledger.get("sealed_holdout_touched") is False, "sealed holdout state drift")
    scores = _mapping(ledger.get("scores"))
    _need(all(scores.get(key) is None for key in ("strict", "strict20", "relaxed", "weak")), "score emitted")
    _need(scores.get("status") == "not_emitted", "score status drift")
    observed = ledger.get("ledger_sha256")
    _need(isinstance(observed, str), "ledger_sha256 missing")
    expected = digest({key: value for key, value in ledger.items() if key != "ledger_sha256"})
    _need(observed == expected, "ledger digest drift")
    return True


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--run-root", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    receipt = _read_json(args.receipt)
    run = _load_run_tree(args.run_root) if args.run_root else {}
    ledger = build_ledger(receipt, run)
    validate_ledger(ledger)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(ledger, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": "score_free", "ledger_sha256": ledger["ledger_sha256"], "out": str(args.out)}, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
