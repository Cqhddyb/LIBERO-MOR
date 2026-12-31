"""Convert an audited RUA host receipt into the canonical full-process card row.

The bridge is deliberately narrow: the external worker may provide declarations
and execution events, but only a separately supplied VLA-Diag physical checker
can populate strict/strict20/relaxed/weak outcomes and process events.  A
transport or execution ambiguity becomes NC and is never retried or converted
to a zero.  The module does not run a policy, simulator, GPU job, or official
RoboRSIBench scorer.
"""
from __future__ import annotations

from hashlib import sha256
import json
from typing import Any, Mapping

PROTOCOL = "vla-diag-rua-full-process-bridge-v1"
HOST_PROTOCOL = "vla-diag-rua-aspire-live-host-v1"
OUTCOMES = ("strict", "strict20", "relaxed", "weak_success")
EVENTS = (
    "route", "first_grasp", "transport", "release", "drop", "regrasp",
    "recovery", "terminal_hold",
)
TIMING_FIELDS = ("wall_s", "sim_s", "policy_wait_s", "p50_latency_ms",
                 "p95_latency_ms", "rtf")


class BridgeError(ValueError):
    """Raised when a host/checker pair cannot be converted safely."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise BridgeError(message)


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def digest(value: Any) -> str:
    raw = value if isinstance(value, bytes) else canonical(value)
    return sha256(raw).hexdigest()


def _text(value: Any, name: str) -> str:
    _need(isinstance(value, str) and value != "", f"{name} must be non-empty text")
    return value


def _sha(value: Any, name: str, *, allow_none: bool = False) -> None:
    if allow_none and value is None:
        return
    _need(isinstance(value, str) and len(value) == 64 and
          all(ch in "0123456789abcdef" for ch in value),
          f"{name} must be a lowercase SHA-256 digest")


def _finite_or_none(value: Any, name: str) -> None:
    if value is None:
        return
    _need(isinstance(value, (int, float)) and not isinstance(value, bool),
          f"{name} must be numeric or null")
    _need(value == value and abs(float(value)) != float("inf"),
          f"{name} must be finite")


def _unknown_execution(receipt: Mapping[str, Any]) -> bool:
    trace = receipt["trace"]
    if trace.get("execution_state") == "unknown_execution":
        return True
    events = trace.get("events", [])
    requests = receipt.get("request_receipts", [])
    return any(
        isinstance(item, Mapping) and item.get("execution_state") == "unknown_execution"
        for item in list(events) + list(requests)
    )


def validate_host_receipt(receipt: Mapping[str, Any]) -> dict[str, Any]:
    """Validate the zero-score RUA host envelope and return detached data."""
    _need(isinstance(receipt, Mapping), "host receipt must be an object")
    required = {"protocol", "manifest_sha256", "task", "trace", "trace_sha256",
                "request_receipts", "score_boundary", "manifest", "receipt_sha256"}
    _need(set(receipt) == required, "host receipt fields drift")
    _need(receipt["protocol"] == HOST_PROTOCOL, "host protocol drift")
    _sha(receipt["manifest_sha256"], "manifest_sha256")
    _sha(receipt["trace_sha256"], "trace_sha256")
    _sha(receipt["receipt_sha256"], "receipt_sha256")
    _need(receipt["trace_sha256"] == digest(receipt["trace"]),
          "trace digest drift")
    body = {key: receipt[key] for key in receipt if key != "receipt_sha256"}
    _need(receipt["receipt_sha256"] == digest(body), "receipt digest drift")
    boundary = receipt["score_boundary"]
    _need(isinstance(boundary, Mapping), "score boundary missing")
    official_claim = boundary.get("official_score_claimed",
                                  boundary.get("official_aspire_score_claimed"))
    _need(boundary.get("physical_trials") == 0 and
          boundary.get("model_scores") == 0 and
          official_claim is False and
          boundary.get("native_vla_leaderboard") is False,
          "RUA receipt crossed the zero-score boundary")
    task = receipt["task"]
    _need(isinstance(task, Mapping), "receipt task missing")
    _need(not task.get("sealed_holdout_touched", False),
          "sealed holdout touched")
    trace = receipt["trace"]
    _need(isinstance(trace, Mapping) and isinstance(trace.get("events"), list),
          "trace events missing")
    _need(isinstance(receipt["request_receipts"], list),
          "request receipts must be a list")
    return {"task": dict(task), "trace": dict(trace), "manifest_sha256": receipt["manifest_sha256"],
            "unknown_execution": _unknown_execution(receipt)}


def _timing(checker: Mapping[str, Any]) -> dict[str, Any]:
    available = checker.get("timing_available")
    _need(isinstance(available, bool), "checker.timing_available must be boolean")
    if not available:
        return {"available": False, **{field: None for field in TIMING_FIELDS}}
    values = checker.get("timing")
    _need(isinstance(values, Mapping), "checker timing missing")
    out = {"available": True}
    for field in TIMING_FIELDS:
        value = values.get(field)
        _finite_or_none(value, f"timing.{field}")
        _need(value is not None, f"timing.{field} missing")
        out[field] = value
    _need(out["wall_s"] > 0 and out["sim_s"] >= 0 and out["rtf"] >= 0,
          "invalid timing values")
    return out


def _checker_fields(checker: Mapping[str, Any]) -> None:
    _need(isinstance(checker, Mapping), "independent checker must be an object")
    for field in ("episode_id", "split", "condition", "status", "checker_sha256",
                  "trajectory_sha256", "replay_sha256"):
        if field in checker:
            _text(checker[field], field) if field in {"episode_id", "split", "condition", "status"} else _sha(checker[field], field, allow_none=True)
        else:
            raise BridgeError(f"checker.{field} missing")
    _need(checker["status"] in {"scored", "NC", "not_run", "invalid"},
          "checker status invalid")
    _need(checker["split"] in {"clean", "id", "ood", "robustness"},
          "checker split invalid")
    for field in OUTCOMES:
        value = checker.get(field)
        _need(value is None or isinstance(value, bool), f"checker.{field} invalid")
    events = checker.get("events")
    _need(isinstance(events, Mapping) and set(events) == set(EVENTS),
          "checker event fields drift")
    for name, value in events.items():
        _need(value is None or (type(value) is int and value >= 0),
              f"checker event {name} invalid")
    ood = checker.get("ood")
    _need(isinstance(ood, Mapping) and set(ood) == {"is_ood", "axes", "seen_status"},
          "checker OOD fields drift")
    _need(isinstance(ood["is_ood"], bool) and isinstance(ood["axes"], list) and
          isinstance(ood["seen_status"], str), "checker OOD values invalid")
    reasons = checker.get("weak_success_reasons", [])
    _need(isinstance(reasons, list) and len(reasons) == len(set(reasons)),
          "checker weak-success reasons invalid")


def to_episode_row(receipt: Mapping[str, Any], checker: Mapping[str, Any]) -> dict[str, Any]:
    """Create one canonical full-process-card row from host + independent check."""
    host = validate_host_receipt(receipt)
    _checker_fields(checker)
    task = host["task"]
    suite = _text(task.get("suite"), "task.suite")
    task_id = task.get("task_id")
    _need(type(task_id) is int and task_id >= 0, "task.task_id invalid")
    _need(not (suite == "libero_object" and task_id in {7, 8, 9}),
          "sealed task cannot enter full-process card")

    unknown = host["unknown_execution"]
    scored = checker["status"] == "scored" and not unknown
    status = "scored" if scored else ("NC" if unknown else checker["status"])
    if status == "scored":
        for field in OUTCOMES:
            if field != "strict20":
                _need(checker[field] is not None,
                      f"scored checker missing {field}")
        _need(checker["trajectory_sha256"] is not None and
              checker["checker_sha256"] is not None,
              "scored checker missing evidence digests")
        weak_reasons = list(checker.get("weak_success_reasons", []))
        outcomes = {field: checker[field] for field in OUTCOMES}
    else:
        weak_reasons = []
        outcomes = {field: None for field in OUTCOMES}

    ood = checker["ood"]
    return {
        "episode_id": checker["episode_id"],
        "suite": suite,
        "task_id": f"{suite}::{task_id}",
        "split": checker["split"],
        "condition": checker["condition"] if not unknown else
                     f"unknown_execution::{checker['condition']}",
        "status": status,
        **outcomes,
        "weak_success_reasons": weak_reasons,
        "events": dict(checker["events"]) if scored else {name: None for name in EVENTS},
        "timing": _timing(checker),
        "ood": {
            "is_ood": bool(ood["is_ood"]),
            "axes": list(ood["axes"]),
            "seen_status": ood["seen_status"],
        },
        "provenance": {
            "trajectory_sha256": checker["trajectory_sha256"] if status == "scored" else None,
            "checker_sha256": checker["checker_sha256"] if status == "scored" else None,
            "manifest_sha256": host["manifest_sha256"],
            "replay_sha256": checker["replay_sha256"],
        },
    }


__all__ = ["BridgeError", "PROTOCOL", "digest", "to_episode_row", "validate_host_receipt"]
