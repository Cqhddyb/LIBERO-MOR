"""Build and validate the no-trial 349C physical pilot registration.

This is a plan-only artifact. It consumes the already checked-in offline
qualification screen, creates deterministic *planned* cell keys, and refuses
to emit a physical score or mark any cell issued. A future executor must use a
separate commit and a host-specific resource lock before spending a key.
"""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Mapping

HERE = Path(__file__).resolve().parent
HOST = HERE.parent / "codex-349-rua-concurrent-host"
SCREEN = HOST / "transfer-screen.json"
PROTOCOL = "vla-diag-rua-349c-physical-pilot-v1"
SELECTED = (0, 9, 22)
LIBRARIES = ("bank1_butter", "bank2_chocolate_pudding")
HOST_MODES = ("serial", "concurrent_3host")


class PlanError(ValueError):
    pass


def canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def digest(value: Any) -> str:
    return sha256(value if isinstance(value, bytes) else canonical(value)).hexdigest()


def need(condition: bool, message: str) -> None:
    if not condition:
        raise PlanError(message)


def load_screen() -> dict[str, Any]:
    need(SCREEN.is_file(), "offline qualification screen is missing")
    screen = json.loads(SCREEN.read_text(encoding="utf-8"))
    need(screen.get("selected") == list(SELECTED), "selected strata drift")
    need(screen.get("requests") == 6, "qualification request count drift")
    need(screen.get("simulation_issued") is False, "qualification already issued simulation")
    need(screen.get("participant_score") is None, "qualification contains a score")
    need(screen.get("valid_pairs") == 20 and screen.get("feasible_triples") == 784,
         "qualification census drift")
    return screen


def build_plan() -> dict[str, Any]:
    screen = load_screen()
    cells: list[dict[str, Any]] = []
    for candidate_index in SELECTED:
        candidate = screen["candidates"][candidate_index]
        for side in sorted(candidate["sides"]):
            row = candidate["sides"][side]
            need(not row["exclude"], f"selected row {candidate_index}/{side} is excluded")
            for library in LIBRARIES:
                for host_mode in HOST_MODES:
                    identity = {
                        "protocol": PROTOCOL,
                        "candidate_index": candidate_index,
                        "side": side,
                        "request": row["request"],
                        "seed": row["seed"],
                        "start": row["start"],
                        "library": library,
                        "host_mode": host_mode,
                    }
                    cells.append({
                        **identity,
                        "trial_key": digest(identity),
                        "issued": False,
                        "score_eligible": False,
                    })
    plan = {
        "protocol": PROTOCOL,
        "screen_sha256": digest(SCREEN.read_bytes()),
        "selected": list(SELECTED),
        "libraries": list(LIBRARIES),
        "host_modes": list(HOST_MODES),
        "cells": cells,
        "runtime": {
            "rate_hz": 20,
            "max_ticks": 280,
            "wall_budget_ms": 120000,
            "one_capture_shared_packet": True,
            "instance_source_stamp": True,
            "independent_replay_required": True,
            "unknown_execution_policy": "preserve_and_do_not_retry",
        },
        "physical_trials": 0,
        "simulation_issued": False,
        "scores_eligible": False,
        "sealed_holdout_touched": False,
    }
    validate_plan(plan)
    return plan


def validate_plan(plan: Mapping[str, Any]) -> bool:
    required = {"protocol", "screen_sha256", "selected", "libraries", "host_modes",
                "cells", "runtime", "physical_trials", "simulation_issued",
                "scores_eligible", "sealed_holdout_touched"}
    need(set(plan) == required, "plan fields drift")
    need(plan["protocol"] == PROTOCOL, "protocol drift")
    need(plan["selected"] == list(SELECTED), "selected drift")
    need(plan["libraries"] == list(LIBRARIES), "library roster drift")
    need(plan["host_modes"] == list(HOST_MODES), "host mode drift")
    need(isinstance(plan["screen_sha256"], str) and len(plan["screen_sha256"]) == 64,
         "screen digest missing")
    runtime = plan["runtime"]
    need(runtime["rate_hz"] == 20 and runtime["max_ticks"] == 280 and
         runtime["wall_budget_ms"] == 120000, "runtime budget drift")
    need(runtime["one_capture_shared_packet"] is True and
         runtime["instance_source_stamp"] is True and
         runtime["independent_replay_required"] is True and
         runtime["unknown_execution_policy"] == "preserve_and_do_not_retry",
         "fairness runtime gate drift")
    cells = plan["cells"]
    need(type(cells) is list and len(cells) == 24, "cell count drift")
    keys = []
    for cell in cells:
        need(set(cell) == {"protocol", "candidate_index", "side", "request", "seed",
                           "start", "library", "host_mode", "trial_key", "issued",
                           "score_eligible"}, "cell fields drift")
        need(cell["protocol"] == PROTOCOL, "cell protocol drift")
        need(cell["candidate_index"] in SELECTED and cell["side"] in {"1", "2"},
             "cell stratum drift")
        need(cell["library"] in LIBRARIES and cell["host_mode"] in HOST_MODES,
             "cell library/mode drift")
        identity = {k: cell[k] for k in
                    ("protocol", "candidate_index", "side", "request", "seed", "start",
                     "library", "host_mode")}
        need(cell["trial_key"] == digest(identity), "trial key drift")
        need(cell["issued"] is False and cell["score_eligible"] is False,
             "plan-only cell was issued or scored")
        keys.append(cell["trial_key"])
    need(len(keys) == len(set(keys)), "duplicate planned trial keys")
    need(plan["physical_trials"] == 0 and plan["simulation_issued"] is False and
         plan["scores_eligible"] is False and plan["sealed_holdout_touched"] is False,
         "plan crossed a score or sealed boundary")
    return True


if __name__ == "__main__":
    result = build_plan()
    print(json.dumps({
        "protocol": result["protocol"], "cells": len(result["cells"]),
        "physical_trials": result["physical_trials"],
        "simulation_issued": result["simulation_issued"],
        "scores_eligible": result["scores_eligible"],
        "plan_sha256": digest(result),
    }, ensure_ascii=False, sort_keys=True))
