"""Fail-closed RUA knowledge-transfer admission for VLA-Diag.

This contract borrows the useful lifecycle pattern common to ASPIRE and
EmbodiedEvo: a writable Playground, a frozen knowledge snapshot, and fresh
Direct/Transfer Exam workspaces.  It does not execute a policy and does not
score a physical episode.  It only proves that an eventual exam run is eligible
to reach the independent VLA-Diag checker.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import PurePosixPath
from typing import Any, Mapping, Sequence

PROTOCOL = "vla-diag-rua-rsi-transfer-admission-v1"
EXPERIMENT = "codex-070-rua-rsi-transfer-admission"
SEALED_TASKS = {"libero_object": frozenset({7, 8, 9})}
DECLARATIONS = frozenset({"done", "give_up", "timeout", "crash"})
EXAM_FORBIDDEN_OPS = frozenset({
    "reset", "skill_write", "skill_create", "lesson_write", "lesson_create",
    "behavior_write", "submit", "finish", "coordinator_write",
})
FROZEN_PREFIXES = ("skills/", "lessons/", "behavior/")
SCORE_BOUNDARY = {
    "physical_trials": 0,
    "model_scores": 0,
    "official_score_imported": False,
    "native_vla_leaderboard": False,
}


class AdmissionError(ValueError):
    pass


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise AdmissionError(message)


def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, allow_nan=False,
                      sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def bytes_digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _token(value: Any, field: str) -> str:
    _need(isinstance(value, str) and value and value == value.strip(),
          f"{field} must be a non-empty string")
    return value


def _phase(value: Any) -> str:
    value = _token(value, "phase")
    _need(value in {"playground", "direct_exam", "transfer_exam"},
          "phase must be playground, direct_exam or transfer_exam")
    return value


def _task_is_sealed(task: Mapping[str, Any]) -> bool:
    suite = str(task.get("suite", ""))
    try:
        task_id = int(task.get("task_id"))
    except (TypeError, ValueError):
        return False
    return task_id in SEALED_TASKS.get(suite, frozenset())


def _norm_path(value: Any) -> str:
    _need(isinstance(value, str) and value, "event path must be a non-empty string")
    value = value.replace("\\", "/").lstrip("/")
    _need(".." not in PurePosixPath(value).parts, "event path cannot escape workspace")
    return value


def _is_frozen_path(path: str) -> bool:
    return any(path == prefix[:-1] or path.startswith(prefix)
               for prefix in FROZEN_PREFIXES)


def _validate_event_log(events: Any, *, phase: str,
                        frozen_manifest_sha256: str | None) -> dict[str, Any]:
    _need(isinstance(events, list), "events must be a list")
    counts: dict[str, int] = {}
    forbidden: list[str] = []
    frozen_writes: list[str] = []
    snapshot_mismatches: list[str] = []
    for index, event in enumerate(events):
        _need(isinstance(event, Mapping), f"event {index} must be an object")
        op = _token(event.get("op"), f"event[{index}].op")
        counts[op] = counts.get(op, 0) + 1
        if phase != "playground" and op in EXAM_FORBIDDEN_OPS:
            forbidden.append(op)
        path = event.get("path")
        if path is not None:
            path = _norm_path(path)
        is_write = bool(event.get("write", False)) or op.endswith("_write") or op.endswith("_create")
        if phase != "playground" and is_write and path and _is_frozen_path(path):
            frozen_writes.append(path)
        if op in {"knowledge_read", "skill_read", "lesson_read", "behavior_read"}:
            observed = event.get("manifest_sha256") or event.get("snapshot_sha256")
            if frozen_manifest_sha256 is None or observed != frozen_manifest_sha256:
                snapshot_mismatches.append(f"event[{index}]")
    return {
        "event_count": len(events),
        "operation_counts": dict(sorted(counts.items())),
        "exam_forbidden_ops": sorted(set(forbidden)),
        "frozen_writes": sorted(set(frozen_writes)),
        "snapshot_mismatches": snapshot_mismatches,
    }


def _manifest_sha256(value: Any) -> str:
    if isinstance(value, bytes):
        raw = value
    elif isinstance(value, str):
        raw = value.encode("utf-8")
    else:
        raise AdmissionError("frozen_manifest must be bytes or text")
    _need(bool(raw.strip()), "frozen_manifest is empty")
    return bytes_digest(raw)


def _validate_frozen_snapshot(snapshot: Any, *, phase: str) -> dict[str, Any] | None:
    if phase == "playground":
        return None
    _need(isinstance(snapshot, Mapping), "exam requires a frozen snapshot")
    _need(snapshot.get("read_only") is True, "frozen snapshot must be read-only")
    _need(isinstance(snapshot.get("manifest_sha256"), str)
          and len(snapshot["manifest_sha256"]) == 64,
          "frozen snapshot manifest_sha256 is required")
    _need(isinstance(snapshot.get("root_paths"), list)
          and snapshot["root_paths"],
          "frozen snapshot root_paths are required")
    _need(all(_is_frozen_path(_norm_path(str(path)) + "/")
              for path in snapshot["root_paths"]),
          "frozen snapshot contains an unfrozen root")
    return dict(snapshot)


def build_admission(*, request: Mapping[str, Any], workspace: Mapping[str, Any],
                    frozen_manifest: bytes | str | None,
                    frozen_snapshot: Mapping[str, Any] | None,
                    events: Sequence[Mapping[str, Any]],
                    declaration: Mapping[str, Any],
                    score_eligible: bool | None = None) -> dict[str, Any]:
    phase = _phase(request.get("phase"))
    task = request.get("task")
    _need(isinstance(task, Mapping), "task must be an object")
    _need(not _task_is_sealed(task), "sealed LIBERO object task entered RUA admission")
    task_name = _token(task.get("name"), "task.name")
    seed = request.get("seed")
    _need(isinstance(seed, int) and not isinstance(seed, bool) and seed >= 0,
          "seed must be a non-negative integer")
    condition = _token(request.get("condition", "clean"), "condition")
    run_id = _token(request.get("run_id"), "run_id")
    _need(isinstance(workspace, Mapping), "workspace must be an object")
    workspace_id = _token(workspace.get("workspace_id"), "workspace.workspace_id")
    fresh = bool(workspace.get("fresh", False))
    source_workspace_id = workspace.get("source_workspace_id")
    source_workspace_id = (None if source_workspace_id is None
                           else _token(source_workspace_id, "workspace.source_workspace_id"))
    if phase == "playground":
        _need(score_eligible is False, "Playground cannot be score eligible")
        _need(workspace.get("reset_allowed") is True,
              "Playground must allow reset")
        _need(workspace.get("skill_write_allowed") is True,
              "Playground must allow knowledge writes")
        _need(not fresh or source_workspace_id is None,
              "Playground cannot claim a transfer workspace")
    else:
        _need(score_eligible is True, "Exam row must be score-eligible candidate")
        _need(workspace.get("reset_allowed") is False,
              "Exam cannot reset")
        _need(workspace.get("skill_write_allowed") is False,
              "Exam cannot write knowledge")
        _need(fresh is True, "Exam requires a fresh workspace")
        _need(source_workspace_id is not None and source_workspace_id != workspace_id,
              "Exam workspace must differ from its source workspace")
    snapshot = _validate_frozen_snapshot(frozen_snapshot, phase=phase)
    manifest_digest = None if frozen_manifest is None else _manifest_sha256(frozen_manifest)
    if phase != "playground":
        _need(manifest_digest is not None, "Exam requires a frozen manifest")
        _need(snapshot is not None and snapshot["manifest_sha256"] == manifest_digest,
              "frozen manifest and snapshot digest differ")
        source_digest = request.get("source_frozen_manifest_sha256")
        if phase == "direct_exam":
            _need(isinstance(request.get("source_playground_id"), str)
                  and request["source_playground_id"],
                  "Direct Exam requires source_playground_id")
        else:
            _need(isinstance(request.get("source_exam_id"), str)
                  and request["source_exam_id"] != run_id,
                  "Transfer Exam requires a distinct source_exam_id")
            _need(source_digest == manifest_digest,
                  "Transfer Exam source frozen manifest drift")
    event_summary = _validate_event_log(events, phase=phase,
                                        frozen_manifest_sha256=manifest_digest)
    _need(not event_summary["exam_forbidden_ops"],
          "exam contains forbidden lifecycle operation")
    _need(not event_summary["frozen_writes"],
          "exam attempted to mutate frozen knowledge")
    _need(not event_summary["snapshot_mismatches"],
          "exam read a knowledge snapshot with a mismatched digest")
    _need(isinstance(declaration, Mapping), "declaration must be an object")
    declaration_kind = _token(declaration.get("kind"), "declaration.kind")
    _need(declaration_kind in DECLARATIONS,
          "declaration.kind must be done, give_up, timeout or crash")
    _need(isinstance(declaration.get("declared"), bool),
          "declaration.declared must be boolean")
    result = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "status": "development_only" if phase == "playground"
                  else "ready_for_independent_checker",
        "request": {
            "run_id": run_id,
            "phase": phase,
            "task": dict(task),
            "seed": seed,
            "condition": condition,
        },
        "workspace": {
            "workspace_id": workspace_id,
            "source_workspace_id": source_workspace_id,
            "fresh": fresh,
            "reset_allowed": bool(workspace.get("reset_allowed")),
            "skill_write_allowed": bool(workspace.get("skill_write_allowed")),
        },
        "knowledge": {
            "frozen": phase != "playground",
            "manifest_sha256": manifest_digest,
            "snapshot": snapshot,
            "source_playground_id": request.get("source_playground_id"),
            "source_exam_id": request.get("source_exam_id"),
        },
        "declaration": dict(declaration),
        "event_audit": event_summary,
        "admission": {
            "score_eligible_candidate": phase != "playground",
            "requires_independent_vla_diag_checker": phase != "playground",
            "requires_cpu_no_render_replay": phase != "playground",
            "official_declaration_is_score": False,
        },
        "score_boundary": dict(SCORE_BOUNDARY),
        "sealed_holdout_touched": False,
    }
    result["receipt_sha256"] = digest(result)
    return result


def validate_receipt(receipt: Mapping[str, Any]) -> bool:
    _need(receipt.get("protocol") == PROTOCOL, "protocol drift")
    _need(receipt.get("experiment") == EXPERIMENT, "experiment drift")
    _need(receipt.get("score_boundary") == SCORE_BOUNDARY, "score boundary drift")
    _need(receipt.get("sealed_holdout_touched") is False, "sealed holdout touched")
    expected = receipt.get("receipt_sha256")
    _need(isinstance(expected, str) and expected == digest(
        {key: value for key, value in receipt.items() if key != "receipt_sha256"}),
          "receipt digest drift")
    return True


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=__import__("pathlib").Path, required=True,
                        help="JSON containing host-owned admission inputs")
    parser.add_argument("--out", type=__import__("pathlib").Path, required=True)
    args = parser.parse_args(argv)
    try:
        payload = json.loads(args.input.read_text(encoding="utf-8"))
        _need(isinstance(payload, Mapping), "input must be a JSON object")
        frozen_manifest = payload.get("frozen_manifest_text")
        receipt = build_admission(
            request=payload["request"],
            workspace=payload["workspace"],
            frozen_manifest=frozen_manifest,
            frozen_snapshot=payload.get("frozen_snapshot"),
            events=payload.get("events", []),
            declaration=payload["declaration"],
            score_eligible=payload.get("score_eligible"),
        )
        validate_receipt(receipt)
    except (OSError, json.JSONDecodeError, KeyError, TypeError, AdmissionError) as exc:
        raise SystemExit(f"admission rejected: {exc}") from exc
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(receipt, ensure_ascii=False, indent=2,
                                    sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": receipt["status"],
                      "receipt_sha256": receipt["receipt_sha256"],
                      "out": str(args.out)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

__all__ = ["AdmissionError", "PROTOCOL", "EXPERIMENT", "SCORE_BOUNDARY",
           "build_admission", "validate_receipt", "digest", "bytes_digest"]
