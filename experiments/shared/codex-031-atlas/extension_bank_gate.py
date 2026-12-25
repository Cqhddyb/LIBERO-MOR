"""AT12: freeze and verify the physical-feasibility gate for the Atlas bank.

The Atlas bank is an extension candidate, not a replacement for the frozen
LIBERO core.  This gate binds the existing syntax, reset, and positive-control
receipts into one machine-readable record.  It never runs a policy and never
turns positive-control outcomes into learned-policy scores.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
from typing import Any


HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import bank_audit


PROTOCOL = "vla-diag-extension-bank-gate-v1"
EXPECTED_PROTOCOLS = {
    "reset": "AT02a-native-reset-v1",
    "positive_control": "AT02f-dual-witness-census-v1",
}


def need(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def raw_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(name: str) -> tuple[Path, dict[str, Any]]:
    path = HERE / name
    need(path.is_file(), f"missing extension artifact: {name}")
    value = json.loads(path.read_text(encoding="utf-8"))
    need(isinstance(value, dict), f"extension artifact is not an object: {name}")
    return path, value


def verify_candidate(candidate: dict[str, Any]) -> dict[str, int | str]:
    recomputed = bank_audit.audit(bank_audit.bank.rows())
    need(candidate == recomputed, "candidate bank does not match generated rows")
    need(candidate["status"] == "candidate", "extension bank must remain candidate")
    need(candidate["policy_runs"] == 0, "candidate bank contains policy runs")
    need(candidate["verified_physical_starts"] == 0,
         "candidate summary must not claim physical starts")
    return {
        "arenas": candidate["arenas"],
        "scene_graphs": candidate["scene_graphs"],
        "matched_starts": candidate["matched_starts"],
        "scene_tasks": candidate["scene_tasks"],
        "requests": candidate["requests"],
        "semantic_goals": candidate["semantic_goals"],
    }


def verify_reset(reset: dict[str, Any], bank_sha256: str) -> dict[str, int | bool]:
    need(reset["protocol"] == EXPECTED_PROTOCOLS["reset"], "reset protocol drift")
    need(reset["bank_sha256"] == bank_sha256, "reset uses a different bank")
    summary = reset["summary"]
    need(summary["groups"] == 20 and summary["accepted"] == 20,
         "reset gate group count drift")
    need(summary["branches"] == 40 and summary["branch_passes"] == 40,
         "reset branch gate drift")
    need(summary["equal_handover"] == 20 and summary["equal_trace"] == 20,
         "reset paired-state equality drift")
    need(summary["exceptions"] == 0 and summary["new_policy_runs"] == 0,
         "reset gate contains policy work or exceptions")
    need(len(reset["rows"]) == summary["groups"], "reset row count drift")
    return {
        "groups": summary["groups"],
        "branches": summary["branches"],
        "accepted": summary["accepted"],
        "equal_handover": summary["equal_handover"],
        "equal_trace": summary["equal_trace"],
        "passed": True,
    }


def verify_positive_control(census: dict[str, Any]) -> dict[str, int | bool]:
    need(census["protocol"] == EXPECTED_PROTOCOLS["positive_control"],
         "positive-control protocol drift")
    need(census["policy_calls"] == 0 and census["privileged"] is True,
         "positive-control evidence boundary drift")
    summary = census["summary"]
    need(summary["semantic_denominator"] == 180 and
         summary["graphs_with_witness"] == 180 and
         summary["graphs_both"] == 168,
         "positive-control graph census drift")
    total = summary["total"]
    need(total["n"] == 360 and total["strict"] == 348 and
         total["strict20"] == 345 and total["followed"] == 345,
         "positive-control denominator drift")
    need(total["wrong"] == 0 and total["other_run3"] == 0,
         "positive-control physical exclusion drift")
    need(summary["replays"] == 360 and summary["policy_calls"] == 0,
         "positive-control replay boundary drift")
    return {
        "scene_graphs": summary["graphs_with_witness"],
        "semantic_denominator": summary["semantic_denominator"],
        "trials": total["n"],
        "strict": total["strict"],
        "strict20": total["strict20"],
        "followed": total["followed"],
        "witnessed": total["witnessed"],
        "wrong": total["wrong"],
        "other_run3": total["other_run3"],
        "policy_calls": census["policy_calls"],
        "passed": True,
    }


def build_gate() -> dict[str, Any]:
    candidate_path, candidate = load_json("candidate.json")
    reset_path, reset = load_json("reset.json")
    census_path, census = load_json("dual_census.json")
    bank_sha256 = candidate["manifest_sha256"]
    bank = verify_candidate(candidate)
    reset_gate = verify_reset(reset, bank_sha256)
    positive_control = verify_positive_control(census)
    artifacts = {
        path.name: raw_sha256(path)
        for path in (candidate_path, reset_path, census_path)
    }
    result = {
        "schema": PROTOCOL,
        "status": "physical_feasibility_passed",
        "native_vla_leaderboard": False,
        "learned_policy_score": None,
        "policy_runs": 0,
        "sealed_libero_object_tasks_touched": False,
        "bank": bank,
        "reset_gate": reset_gate,
        "positive_control_gate": positive_control,
        "eligible_physical_denominator": {
            "strict": positive_control["strict"],
            "strict20_followed": positive_control["strict20"],
            "followed": positive_control["followed"],
            "rule": "Only witnessed positive-control starts may enter a future learned-policy run; keep the 12 strict failures excluded and visible.",
        },
        "artifacts_sha256": artifacts,
        "exclusions": [
            "candidate syntax counts are not physical feasibility",
            "positive-control trajectories are not learned-policy scores",
            "no historical Core or Pace row is reused",
            "no LIBERO object tasks 7-9 are read, rendered, trained or scored",
        ],
    }
    validate_gate(result)
    return result


def validate_gate(result: dict[str, Any]) -> None:
    need(result.get("schema") == PROTOCOL, "wrong extension gate schema")
    need(result.get("status") == "physical_feasibility_passed",
         "extension gate status drift")
    need(result.get("native_vla_leaderboard") is False and
         result.get("learned_policy_score") is None and
         result.get("policy_runs") == 0,
         "learned-policy score boundary drift")
    need(result.get("sealed_libero_object_tasks_touched") is False,
         "sealed task boundary drift")
    reset = result.get("reset_gate", {})
    positive = result.get("positive_control_gate", {})
    need(reset.get("passed") is True and positive.get("passed") is True,
         "extension gate sub-check failed")
    need(positive.get("strict") == 348 and
         positive.get("strict20") == 345,
         "published physical denominator drift")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    if args.verify:
        raw = args.verify.read_bytes().replace(b"\r\n", b"\n")
        result = json.loads(raw)
        validate_gate(result)
        need(json.dumps(result, sort_keys=True, separators=(",", ":"),
                        ensure_ascii=False).encode() + b"\n" == raw,
             "extension gate bytes changed")
    else:
        result = build_gate()
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(
                json.dumps(result, sort_keys=True, separators=(",", ":"),
                           ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
    print(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False))


if __name__ == "__main__":
    main()
