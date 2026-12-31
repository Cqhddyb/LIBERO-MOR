"""Convert an audited RUA host receipt into the canonical full-process card row.

The bridge is deliberately narrow: the external worker may provide declarations
and execution events, but only a separately supplied VLA-Diag physical checker
can populate strict/strict20/relaxed/weak outcomes and process events.  A
transport or execution ambiguity becomes NC and is never retried or converted
to a zero.  The module does not run a policy, simulator, GPU job, or official
RoboRSIBench scorer.
"""
from __future__ import annotations

from pathlib import Path
import sys
import math
from typing import Any, Mapping

SHARED = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(SHARED / "codex-044-rua-roborsibench-live-host"),
                str(SHARED / "codex-041-full-process-diagnostic-card")]
import roborsi_live_host as live
import full_process_card as card

PROTOCOL = "vla-diag-rua-full-process-bridge-v2"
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


# Receipt identity belongs to the host; in particular, preserve its Unicode escaping.
canonical, digest = live.encode, live.digest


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


def _account(receipt: Mapping[str, Any]) -> tuple[bool, bool]:
    """Check the ordered 044 action receipts, independently of the declaration."""
    events = receipt["trace"]["events"]
    requests = receipt["request_receipts"]
    seen = {}
    unknown = False
    complete = bool(requests)
    remaining = None
    frame = 0
    for i, event in enumerate(events):
        op = event["op"]
        if op in ("done", "give_up"):
            _need(i == len(events) - 1, "early declaration")
        if op in ("action", "robot.move_joints", "plan_ee", "plan_motion",
                  "navigation.map", "robot.get_state"):
            frame += 1  # 044 increments even for an unexecuted request.
        if "frame" in event:
            _need(event["frame"] == frame, "host frame sequence drift")
        if op in ("action", "robot.move_joints"):
            _need(not unknown, "execution continued after an unresolved request")
            _need(len(seen) < len(requests), "missing action receipt")
            req = requests[len(seen)]
            _need(isinstance(req, Mapping), "invalid action receipt")
            request_id = _text(req.get("request_id"), "request_id")
            _need(request_id not in seen, "duplicate action receipt")
            seen[request_id] = req
            before = event["budget_before"]
            _need((remaining is None or remaining == before) and
                  event["admitted_steps"] == min(event["requested_steps"], before),
                  "action budget discontinuity")
            remaining = event["budget_after"]
            n = event["executed_steps"]
            if event["observation_ref"] is not None:
                ref = live._reference("obs", {"frame": frame, "request_id": request_id})
                _need(n > 0 and event["observation_ref"] == ref, "action reference drift")
            expected = {k: event[k] for k in ("requested_steps", "admitted_steps", "executed_steps", "observation_ref")}
            state = ("not_executed" if not n else
                     "executed" if n == event["requested_steps"] else "partially_executed")
            expected.update(request_id=f"action-{len(seen):04d}", execution_state=state,
                            start_frame=event["frame"] - int(n > 0), end_frame=event["frame"] if n else None)
            # 044 only emits "unknown" on a status lookup, not as an action receipt.
            _need(event["status"] == state and canonical(req) == canonical(expected),
                  "event and request accounting differ")
            complete = complete and state == "executed"
        elif op == "request.status":
            if event["status"] != "completed" or event["execution_state"] == "unknown":
                unknown = True
            else:
                req = seen.get(event["request_id"])
                _need(req is not None and all(event[k] == req[k] for k in
                      ("execution_state", "executed_steps")), "unbound status query")
    _need(len(seen) == len(requests), "extra action receipt")
    return unknown, complete


def validate_host_receipt(receipt: Mapping[str, Any]) -> dict[str, Any]:
    """Use 044 itself; a self-rehashed minimal dictionary is not an official receipt."""
    try:
        live.validate_receipt(receipt)
        _need(canonical(receipt["score_boundary"]) == canonical(live.SCORE_BOUNDARY),
              "changed score boundary")
        trace = receipt["trace"]
        _need(trace["phase"] == "exam", "practice must not enter an Exam card")
        allowed = receipt["manifest"]["surface_manifest"]["observation"]["policy_available_keys"]
        _need(set(trace["available_keys"]) == set(allowed), "changed Exam view")
        _need(trace["timing"]["inference_wait_ms"] <= trace["timing"]["wall_ms"],
              "host inference wait exceeds wall clock")
        unknown, complete = _account(receipt)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        raise BridgeError(f"invalid host receipt: {exc}") from exc
    return {"task": dict(receipt["task"]), "trace": dict(trace),
            "manifest_sha256": receipt["manifest_sha256"], "unknown_execution": unknown,
            "complete_execution": complete}


def _timing(checker: Mapping[str, Any], host_time: Mapping[str, Any]) -> dict[str, Any]:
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
    _need(out["wall_s"] > 0 and out["sim_s"] >= 0 and
          0 <= out["policy_wait_s"] <= out["wall_s"] and
          0 <= out["p50_latency_ms"] <= out["p95_latency_ms"] and
          math.isclose(out["rtf"], out["sim_s"]/out["wall_s"], rel_tol=1e-6, abs_tol=1e-9),
          "invalid timing values")
    for field, source in (("wall_s", "wall_ms"), ("policy_wait_s", "inference_wait_ms")):
        _need(math.isclose(out[field], host_time[source]/1000, rel_tol=1e-6, abs_tol=1e-9),
              f"checker and host disagree on {field}")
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
    _need(isinstance(reasons, list) and all(type(x) is str for x in reasons) and
          len(reasons) == len(set(reasons)),
          "checker weak-success reasons invalid")


def to_episode_row(receipt: Mapping[str, Any], checker: Mapping[str, Any]) -> dict[str, Any]:
    """Create one canonical full-process-card row from host + independent check."""
    host = validate_host_receipt(receipt)
    _checker_fields(checker)
    _need(checker.get("host_receipt_sha256") == receipt["receipt_sha256"],
          "independent checker is not bound to this host receipt")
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
        _need(host["complete_execution"] and checker["replay_sha256"] is not None,
              "scored row requires executed commands and an independent replay")
        for field in OUTCOMES:
            if field != "strict20":
                _need(checker.get(field) is not None,
                      f"scored checker missing {field}")
        _need(checker["trajectory_sha256"] is not None and
              checker["checker_sha256"] is not None,
              "scored checker missing evidence digests")
        weak_reasons = list(checker.get("weak_success_reasons", []))
        outcomes = {field: checker.get(field) for field in OUTCOMES}
    else:
        weak_reasons = []
        outcomes = {field: None for field in OUTCOMES}

    ood = checker["ood"]
    row = {
        "episode_id": checker["episode_id"],
        "suite": suite,
        "task_id": str(task_id),  # 041 joins suite and task_id once.
        "split": checker["split"],
        "condition": checker["condition"] if not unknown else
                     f"unknown_execution::{checker['condition']}",
        "status": status,
        **outcomes,
        "weak_success_reasons": weak_reasons,
        "events": dict(checker["events"]) if scored else {name: None for name in EVENTS},
        "timing": _timing(checker, host["trace"]["timing"]),
        "ood": {
            "is_ood": bool(ood["is_ood"]),
            "axes": list(ood["axes"]),
            "seen_status": ood["seen_status"],
        },
        "provenance": {
            "trajectory_sha256": checker["trajectory_sha256"] if status in {"scored", "invalid"} else None,
            "checker_sha256": checker["checker_sha256"] if status in {"scored", "invalid"} else None,
            "manifest_sha256": host["manifest_sha256"],
            "replay_sha256": checker["replay_sha256"] if status in {"scored", "invalid"} else None,
        },
    }
    try:
        return card.validate_episode(row)
    except (card.CardError, TypeError) as exc:
        raise BridgeError(f"not a valid 041 row: {exc}") from exc


__all__ = ["BridgeError", "PROTOCOL", "digest", "to_episode_row", "validate_host_receipt"]
