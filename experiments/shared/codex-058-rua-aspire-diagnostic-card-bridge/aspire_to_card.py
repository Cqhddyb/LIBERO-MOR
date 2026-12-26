"""Convert an ASPIRE host receipt and independent checker receipt to one
canonical VLA-Diag full-process episode.

This module is deliberately fail-closed: it never imports official ASPIRE
success and it never turns missing replay evidence into a score.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from hashlib import sha256
from pathlib import Path
from typing import Any, Mapping

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CARD_ROOT = ROOT / "experiments" / "shared" / "codex-041-full-process-diagnostic-card"
if str(CARD_ROOT) not in sys.path:
    sys.path.insert(0, str(CARD_ROOT))
from full_process_card import CardError, validate_episode  # noqa: E402

PROTOCOL = "vla-diag-rua-aspire-diagnostic-card-bridge-v1"
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
EVENTS = ("route", "first_grasp", "transport", "release", "drop", "regrasp", "recovery", "terminal_hold")
REASONS = {"multi_attempt_recovered", "benign_collateral", "late_strict_loss", "intermediate_failure_recovered", "other"}


class BridgeError(ValueError):
    pass


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise BridgeError(message)


def _read(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    _need(isinstance(value, dict), f"{path} must contain a JSON object")
    return value


def _sha(value: Any, name: str, *, nullable: bool = False) -> str | None:
    if value is None and nullable:
        return None
    _need(isinstance(value, str) and SHA256_RE.fullmatch(value) is not None, f"{name} must be lowercase SHA-256")
    return value


def _nonnegative_number(value: Any, name: str, *, nullable: bool = True) -> float | None:
    if value is None and nullable:
        return None
    _need(isinstance(value, (int, float)) and not isinstance(value, bool) and float(value) >= 0, f"{name} must be non-negative")
    return float(value)


def _events(value: Any) -> dict[str, int | None]:
    _need(isinstance(value, Mapping) and set(value) == set(EVENTS), "checker events fields drift")
    result: dict[str, int | None] = {}
    for name in EVENTS:
        item = value[name]
        _need(item is None or (isinstance(item, int) and not isinstance(item, bool) and item >= 0), f"events.{name} must be tick or null")
        result[name] = item
    return result


def _timing(value: Any) -> dict[str, Any]:
    fields = {"available", "wall_s", "sim_s", "policy_wait_s", "p50_latency_ms", "p95_latency_ms", "rtf"}
    _need(isinstance(value, Mapping) and set(value) == fields, "checker timing fields drift")
    available = value["available"]
    _need(isinstance(available, bool), "timing.available must be bool")
    result = {"available": available}
    for name in sorted(fields - {"available"}):
        result[name] = _nonnegative_number(value[name], f"timing.{name}")
    if available:
        _need(result["wall_s"] is not None and result["sim_s"] is not None and result["wall_s"] > 0 and result["rtf"] is not None, "available timing requires wall_s, sim_s and rtf")
    else:
        _need(all(result[name] is None for name in fields - {"available"}), "unavailable timing must be null")
    return result


def build_episode(*, host: Mapping[str, Any], checker: Mapping[str, Any], identity: Mapping[str, Any]) -> dict[str, Any]:
    required_identity = {"episode_id", "suite", "task_id", "split", "condition", "ood"}
    _need(set(identity) == required_identity, "identity fields drift")
    _need(identity["split"] in {"clean", "id", "ood", "robustness"}, "invalid split")
    _need(isinstance(identity["ood"], Mapping), "identity.ood must be an object")
    _need(set(identity["ood"]) == {"is_ood", "axes", "seen_status"}, "identity.ood fields drift")
    _need(isinstance(identity["ood"]["is_ood"], bool), "identity.ood.is_ood must be bool")
    _need(isinstance(identity["ood"]["axes"], list), "identity.ood.axes must be a list")
    _need(identity["ood"]["seen_status"] in {"seen", "held_out", "mixed", "unknown"}, "invalid seen_status")

    trace_sha = _sha(host.get("trace_sha256"), "host.trace_sha256")
    manifest_sha = _sha(host.get("manifest_sha256"), "host.manifest_sha256")
    checker_sha = _sha(checker.get("checker_sha256"), "checker.checker_sha256")
    replay_sha = _sha(checker.get("replay_sha256"), "checker.replay_sha256", nullable=True)
    _need(isinstance(host.get("trace"), Mapping), "host.trace is missing")
    _need(host.get("score_boundary", {}).get("official_score_claimed", False) is False, "official score claim cannot enter bridge")

    admitted = bool(checker.get("admitted")) and replay_sha is not None
    status = "scored" if admitted else "not_run"
    outcomes = {name: checker.get(name) for name in ("strict", "strict20", "relaxed", "weak_success")}
    reasons = checker.get("weak_success_reasons", [])
    _need(isinstance(reasons, list) and len(reasons) == len(set(reasons)) and all(isinstance(x, str) and x in REASONS for x in reasons), "weak_success_reasons invalid")
    if not admitted:
        outcomes = {name: None for name in outcomes}
        reasons = []
    else:
        for name, value in outcomes.items():
            _need(isinstance(value, bool) or value is None, f"checker.{name} must be bool or null")
        if outcomes["weak_success"] is not True:
            _need(not reasons, "weak-success reasons require weak_success=true")

    row = {
        "episode_id": str(identity["episode_id"]),
        "suite": str(identity["suite"]),
        "task_id": str(identity["task_id"]),
        "split": identity["split"],
        "condition": str(identity["condition"]),
        "status": status,
        **outcomes,
        "weak_success_reasons": reasons,
        "events": _events(checker.get("events")),
        "timing": _timing(checker.get("timing")),
        "ood": dict(identity["ood"]),
        "provenance": {
            "trajectory_sha256": trace_sha,
            "checker_sha256": checker_sha,
            "manifest_sha256": manifest_sha,
            "replay_sha256": replay_sha,
        },
    }
    try:
        return validate_episode(row)
    except CardError as exc:
        raise BridgeError(str(exc)) from exc


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host-receipt", type=Path, required=True)
    parser.add_argument("--checker-receipt", type=Path, required=True)
    parser.add_argument("--identity", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    row = build_episode(host=_read(args.host_receipt), checker=_read(args.checker_receipt), identity=_read(args.identity))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(row, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": row["status"], "episode_id": row["episode_id"], "out": str(args.out)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
