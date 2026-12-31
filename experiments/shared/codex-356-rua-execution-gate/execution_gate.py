"""No-retry execution ledger for the registered 349C RUA physical pilot.

This is an execution gate, not an executor.  It creates a deterministic ledger
for the 24 already registered cells and enforces one-way state transitions,
resource provenance, preflight/IPC gates, and terminal handling of unknown
execution.  It deliberately has no SSH, GPU, simulator, policy import or trial
key issuer.  A future physical runner must call the gate with explicit
three-party authorization in a separate execution commit.
"""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Mapping

PROTOCOL = "vla-diag-rua-349c-execution-gate-v1"
STATES = ("planned", "reserved", "running", "closed", "unknown_execution", "rejected")
TERMINAL = frozenset({"closed", "unknown_execution", "rejected"})
EXECUTION_STATUSES = frozenset({"executed", "unknown_execution", "rejected"})


class GateError(ValueError):
    pass


def canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest(value: Any) -> str:
    raw = value if isinstance(value, bytes) else canonical(value)
    return sha256(raw).hexdigest()


def need(condition: bool, message: str) -> None:
    if not condition:
        raise GateError(message)


def _load_plan_module():
    import importlib.util
    here = Path(__file__).resolve().parent
    plan_path = here.parent / "codex-352-rua-349c-physical-pilot" / "plan352.py"
    need(plan_path.is_file(), "codex-352 plan is missing")
    spec = importlib.util.spec_from_file_location("plan352_for_gate", plan_path)
    need(spec is not None and spec.loader is not None, "cannot load codex-352 plan")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_registered_plan() -> dict[str, Any]:
    module = _load_plan_module()
    plan = module.build_plan()
    need(module.validate_plan(plan), "registered pilot plan failed validation")
    return plan


def build_ledger(plan: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Create a score-free ledger with every registered cell still planned."""
    if plan is None:
        plan = load_registered_plan()
    need(plan.get("simulation_issued") is False and plan.get("physical_trials") == 0,
         "cannot build a ledger from an already issued plan")
    cells = []
    for cell in plan["cells"]:
        cells.append({
            "trial_key": cell["trial_key"],
            "candidate_index": cell["candidate_index"],
            "side": cell["side"],
            "library": cell["library"],
            "host_mode": cell["host_mode"],
            "state": "planned",
            "resource": None,
            "preflight": None,
            "ipc": None,
            "receipt_sha256": None,
            "checker_sha256": None,
            "execution_status": None,
            "retryable": False,
            "score_eligible": False,
        })
    ledger = {
        "protocol": PROTOCOL,
        "plan_sha256": digest(plan),
        "cells": cells,
        "physical_trials": 0,
        "simulation_issued": False,
        "scores_eligible": False,
        "sealed_holdout_touched": False,
        "no_retry_policy": "terminal_unknown_or_rejected",
    }
    validate_ledger(ledger, plan=plan)
    return ledger


def validate_ledger(ledger: Mapping[str, Any], *, plan: Mapping[str, Any] | None = None) -> bool:
    if plan is None:
        plan = load_registered_plan()
    required = {"protocol", "plan_sha256", "cells", "physical_trials",
                "simulation_issued", "scores_eligible", "sealed_holdout_touched",
                "no_retry_policy"}
    need(set(ledger) == required, "ledger fields drift")
    need(ledger["protocol"] == PROTOCOL, "ledger protocol drift")
    need(ledger["plan_sha256"] == digest(plan), "registered plan digest drift")
    need(ledger["no_retry_policy"] == "terminal_unknown_or_rejected",
         "no-retry policy drift")
    need(ledger["physical_trials"] >= 0 and ledger["simulation_issued"] in {True, False},
         "ledger boundary fields invalid")
    need(ledger["sealed_holdout_touched"] is False, "sealed holdout touched")
    expected = {cell["trial_key"]: cell for cell in plan["cells"]}
    rows = ledger["cells"]
    need(isinstance(rows, list) and len(rows) == len(expected), "ledger cell count drift")
    seen = set()
    for row in rows:
        fields = {"trial_key", "candidate_index", "side", "library", "host_mode",
                  "state", "resource", "preflight", "ipc", "receipt_sha256",
                  "checker_sha256", "execution_status", "retryable", "score_eligible"}
        need(isinstance(row, Mapping) and set(row) == fields, "ledger cell fields drift")
        key = row["trial_key"]
        need(key in expected and key not in seen, "unknown or duplicate trial key")
        seen.add(key)
        source = expected[key]
        for field in ("candidate_index", "side", "library", "host_mode"):
            need(row[field] == source[field], f"cell {field} drift")
        need(row["state"] in STATES, "unknown cell state")
        need(row["retryable"] is False, "RUA cells are never retryable")
        if row["state"] == "planned":
            need(all(row[field] is None for field in
                     ("resource", "preflight", "ipc", "receipt_sha256",
                      "checker_sha256", "execution_status")),
                 "planned cell already has execution evidence")
        if row["state"] in {"reserved", "running"}:
            need(isinstance(row["resource"], Mapping), "active cell lacks resource receipt")
            need(row["resource"].get("host_id") and row["resource"].get("lease_id"),
                 "active cell lacks host/lease")
        if row["state"] in TERMINAL:
            need(row["execution_status"] in EXECUTION_STATUSES,
                 "terminal cell lacks execution status")
            need(row["score_eligible"] is False,
                 "execution gate cannot open score eligibility")
            need(isinstance(row["receipt_sha256"], str) and len(row["receipt_sha256"]) == 64,
                 "terminal cell lacks receipt hash")
            if row["state"] == "unknown_execution":
                need(row["execution_status"] == "unknown_execution" and
                     row["score_eligible"] is False,
                     "unknown execution crossed score boundary")
            if row["state"] == "rejected":
                need(row["execution_status"] == "rejected" and
                     row["score_eligible"] is False,
                     "rejected cell crossed score boundary")
    need(seen == set(expected), "ledger omitted a planned trial")
    return True


def _cell(ledger: dict[str, Any], trial_key: str) -> dict[str, Any]:
    for row in ledger["cells"]:
        if row["trial_key"] == trial_key:
            return row
    raise GateError("unknown trial key")


def reserve(ledger: dict[str, Any], trial_key: str, *, host_id: str,
            lease_id: str) -> dict[str, Any]:
    row = _cell(ledger, trial_key)
    need(row["state"] == "planned", "only planned cells can be reserved")
    need(isinstance(host_id, str) and host_id and isinstance(lease_id, str) and lease_id,
         "host resource receipt is required")
    row["state"] = "reserved"
    row["resource"] = {"host_id": host_id, "lease_id": lease_id}
    validate_ledger(ledger)
    return dict(row)


def start(ledger: dict[str, Any], trial_key: str, *, preflight: Mapping[str, Any],
          ipc: Mapping[str, Any]) -> dict[str, Any]:
    row = _cell(ledger, trial_key)
    need(row["state"] == "reserved", "only reserved cells can start")
    need(preflight.get("status") in {"passed", "admissible_score_free"},
         "manifest preflight did not pass")
    need(ipc.get("status") in {"passed", "score_free_pass"},
         "external worker IPC did not pass")
    row["preflight"] = dict(preflight)
    row["ipc"] = dict(ipc)
    row["state"] = "running"
    validate_ledger(ledger)
    return dict(row)


def close(ledger: dict[str, Any], trial_key: str, *, execution_status: str,
          receipt_sha256: str, checker_sha256: str | None = None,
          score_eligible: bool = False) -> dict[str, Any]:
    """Close exactly once; unknown/rejected are terminal and never retried."""
    row = _cell(ledger, trial_key)
    need(row["state"] == "running", "only running cells can close")
    need(execution_status in EXECUTION_STATUSES, "invalid execution status")
    need(isinstance(receipt_sha256, str) and len(receipt_sha256) == 64,
         "receipt hash is required")
    if checker_sha256 is not None:
        need(isinstance(checker_sha256, str) and len(checker_sha256) == 64,
             "invalid checker hash")
    need(score_eligible is False,
         "execution gate cannot open score eligibility; use the card bridge")
    row["execution_status"] = execution_status
    row["receipt_sha256"] = receipt_sha256
    row["checker_sha256"] = checker_sha256
    row["score_eligible"] = bool(score_eligible)
    row["state"] = {
        "executed": "closed",
        "unknown_execution": "unknown_execution",
        "rejected": "rejected",
    }[execution_status]
    # The gate never computes a physical score; even executed cells await the
    # independent full-process card bridge and replay verifier.
    ledger["physical_trials"] += 1
    ledger["scores_eligible"] = False
    validate_ledger(ledger)
    return dict(row)


def retry(ledger: Mapping[str, Any], trial_key: str) -> None:
    row = _cell(dict(ledger), trial_key)  # lookup only
    raise GateError(f"trial {row['trial_key']} is terminal/non-retryable by policy")


def dry_run_receipt(ledger: Mapping[str, Any]) -> dict[str, Any]:
    plan = load_registered_plan()
    validate_ledger(ledger, plan=plan)
    return {
        "protocol": PROTOCOL,
        "status": "dry_run_only",
        "cells": len(ledger["cells"]),
        "planned": sum(row["state"] == "planned" for row in ledger["cells"]),
        "physical_trials": 0,
        "simulation_issued": False,
        "scores_eligible": False,
        "sealed_holdout_touched": False,
        "ledger_sha256": digest(ledger),
    }


def authorize_real_run(authorization: Mapping[str, Any]) -> bool:
    """Require explicit user/Codex/Gemini approval before a future executor."""
    need(isinstance(authorization, Mapping), "authorization must be an object")
    for actor in ("user", "codex", "gemini"):
        need(authorization.get(actor) is True, f"missing {actor} authorization")
    need(authorization.get("scope") == "codex-356-rua-349c-physical-execution",
         "authorization scope mismatch")
    return True


if __name__ == "__main__":
    ledger = build_ledger()
    print(json.dumps(dry_run_receipt(ledger), ensure_ascii=False, sort_keys=True))
