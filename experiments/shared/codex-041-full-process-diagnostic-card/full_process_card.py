"""Canonical full-process Diagnostic Card contract.

This module is evaluator-side and backend-neutral.  It consumes already audited
per-episode records from native VLA, RoboTwin/WAM, or RUA adapters and produces
one fail-closed card with separate denominators for strict, strict20, relaxed,
weak-success, event-stage, OOD, and timing metrics.

It never turns NC/not-run/invalid episodes into zeros and never infers timing
from simulator time.  The physical checker and replay verifier remain the
source of the episode fields; this module only aggregates their receipts.
"""
from __future__ import annotations

from collections import defaultdict
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import median
from typing import Any, Iterable, Mapping, Sequence


SCHEMA_VERSION = "vla-diag-full-process-card-v1"
PROTOCOL = "vla-diag-full-process-card-v1"
STATUS = frozenset({"scored", "NC", "not_run", "invalid"})
SPLITS = frozenset({"clean", "id", "ood", "robustness"})
SEEN_STATUS = frozenset({"seen", "held_out", "mixed", "unknown"})
EVENTS = (
    "route",
    "first_grasp",
    "transport",
    "release",
    "drop",
    "regrasp",
    "recovery",
    "terminal_hold",
)
OUTCOMES = ("strict", "strict20", "relaxed", "weak_success")
TIMING_FIELDS = (
    "wall_s",
    "sim_s",
    "policy_wait_s",
    "p50_latency_ms",
    "p95_latency_ms",
    "rtf",
)
HEX64 = frozenset("0123456789abcdef")
REASONS = frozenset({
    "multi_attempt_recovered",
    "benign_collateral",
    "late_strict_loss",
    "intermediate_failure_recovered",
    "other",
})


class CardError(ValueError):
    """Raised when an episode or card violates the public contract."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise CardError(message)


def canonical_bytes(value: Any) -> bytes:
    try:
        return json.dumps(
            value,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise CardError(f"not canonical JSON: {exc}") from exc


def digest(value: Any) -> str:
    raw = value if isinstance(value, bytes) else canonical_bytes(value)
    return sha256(raw).hexdigest()


def _sha(value: Any, name: str, *, allow_none: bool = False) -> None:
    if allow_none and value is None:
        return
    _need(
        isinstance(value, str)
        and len(value) == 64
        and all(ch in HEX64 for ch in value),
        f"{name} must be a lowercase SHA-256 digest",
    )


def _text(value: Any, name: str) -> None:
    _need(isinstance(value, str) and bool(value) and "\x00" not in value, name)


def _finite(value: Any, name: str, *, allow_none: bool = False) -> None:
    if allow_none and value is None:
        return
    _need(
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
        and float(value) >= 0,
        f"{name} must be a finite non-negative number",
    )


def _bool_or_none(value: Any, name: str) -> None:
    _need(value is None or isinstance(value, bool), f"{name} must be bool or null")


def _tick(value: Any, name: str) -> None:
    _need(
        value is None
        or (isinstance(value, int) and not isinstance(value, bool) and value >= 0),
        f"{name} must be a non-negative tick or null",
    )


def _rate(numerator: int, denominator: int) -> dict[str, Any]:
    return {
        "numerator": int(numerator),
        "denominator": int(denominator),
        "rate": None if denominator == 0 else numerator / denominator,
    }


def _quantile(values: Sequence[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(float(v) for v in values)
    if len(ordered) == 1:
        return ordered[0]
    pos = (len(ordered) - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return ordered[lo]
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo)


def validate_episode(row: Mapping[str, Any], *, index: int | None = None) -> dict[str, Any]:
    """Validate one canonical episode record and return a detached copy."""
    prefix = "episode" if index is None else f"episode[{index}]"
    required = {
        "episode_id",
        "suite",
        "task_id",
        "split",
        "condition",
        "status",
        "strict",
        "strict20",
        "relaxed",
        "weak_success",
        "weak_success_reasons",
        "events",
        "timing",
        "ood",
        "provenance",
    }
    _need(isinstance(row, Mapping) and set(row) == required, f"{prefix} fields drift")
    out = dict(row)
    for field in ("episode_id", "suite", "task_id", "condition"):
        _text(out[field], f"{prefix}.{field} invalid")
    _need(out["split"] in SPLITS, f"{prefix}.split invalid")
    _need(out["status"] in STATUS, f"{prefix}.status invalid")

    for field in OUTCOMES:
        _bool_or_none(out[field], f"{prefix}.{field}")
    reasons = out["weak_success_reasons"]
    _need(
        isinstance(reasons, list)
        and len(reasons) == len(set(reasons))
        and all(isinstance(x, str) and x in REASONS for x in reasons),
        f"{prefix}.weak_success_reasons invalid",
    )
    if out["weak_success"] is not True:
        _need(not reasons, f"{prefix} has weak-success reasons without weak_success")
    if out["status"] == "scored":
        for field in OUTCOMES:
            if field != "strict20":
                _need(out[field] is not None, f"{prefix}.{field} missing for scored episode")
    else:
        _need(all(out[field] is None for field in OUTCOMES), f"{prefix} non-scored outcome is not null")
        _need(not reasons, f"{prefix} non-scored weak-success reasons are not empty")

    events = out["events"]
    _need(isinstance(events, Mapping) and set(events) == set(EVENTS), f"{prefix}.events fields drift")
    for name, value in events.items():
        _tick(value, f"{prefix}.events.{name}")

    timing = out["timing"]
    _need(
        isinstance(timing, Mapping)
        and set(timing) == {"available", *TIMING_FIELDS},
        f"{prefix}.timing fields drift",
    )
    _need(isinstance(timing["available"], bool), f"{prefix}.timing.available invalid")
    for name in TIMING_FIELDS:
        _finite(timing[name], f"{prefix}.timing.{name}", allow_none=True)
    if timing["available"]:
        _need(timing["wall_s"] is not None and timing["sim_s"] is not None,
              f"{prefix}.timing clock is incomplete")
        _need(timing["wall_s"] > 0, f"{prefix}.timing.wall_s must be positive")
        _need(timing["rtf"] is not None, f"{prefix}.timing.rtf missing")
    else:
        _need(all(timing[name] is None for name in TIMING_FIELDS),
              f"{prefix}.timing unavailable must be all null")

    ood = out["ood"]
    _need(isinstance(ood, Mapping) and set(ood) == {"is_ood", "axes", "seen_status"},
          f"{prefix}.ood fields drift")
    _need(isinstance(ood["is_ood"], bool), f"{prefix}.ood.is_ood invalid")
    _need(
        isinstance(ood["axes"], list)
        and len(ood["axes"]) == len(set(ood["axes"]))
        and all(isinstance(x, str) and x for x in ood["axes"]),
        f"{prefix}.ood.axes invalid",
    )
    _need(ood["seen_status"] in SEEN_STATUS, f"{prefix}.ood.seen_status invalid")
    if ood["is_ood"]:
        _need(bool(ood["axes"]), f"{prefix}.ood episode has no axis")
    else:
        _need(not ood["axes"], f"{prefix}.clean episode has OOD axes")

    provenance = out["provenance"]
    _need(
        isinstance(provenance, Mapping)
        and set(provenance) == {"trajectory_sha256", "checker_sha256", "manifest_sha256", "replay_sha256"},
        f"{prefix}.provenance fields drift",
    )
    for name in provenance:
        # NC / not_run slots have no physical trajectory. Do not invent hashes.
        absent = out["status"] in {"NC", "not_run"} and name in {"trajectory_sha256", "checker_sha256"}
        _sha(provenance[name], f"{prefix}.provenance.{name}", allow_none=absent or name == "replay_sha256")
    return out


def _group_rates(rows: Sequence[dict[str, Any]], key_fn) -> dict[str, Any]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        groups[str(key_fn(row))].append(row)
    out = {}
    for key in sorted(groups):
        group = groups[key]
        out[key] = {
            "episodes": len(group),
            "status_counts": _status_counts(group),
            "strict": _outcome_rate(group, "strict"),
            "strict20": _outcome_rate(group, "strict20", followed=True),
            "relaxed": _outcome_rate(group, "relaxed"),
            "weak_success": _outcome_rate(group, "weak_success"),
        }
    return out


def _status_counts(rows: Sequence[dict[str, Any]]) -> dict[str, int]:
    counts = {name: 0 for name in sorted(STATUS)}
    for row in rows:
        counts[row["status"]] += 1
    return counts


def _outcome_rate(rows: Sequence[dict[str, Any]], field: str, *, followed: bool = False) -> dict[str, Any]:
    if followed:
        eligible = [row for row in rows if row["strict20"] is not None]
    else:
        eligible = [row for row in rows if row[field] is not None]
    return _rate(sum(row[field] is True for row in eligible), len(eligible))


def _timing(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    timed = [row["timing"] for row in rows if row["timing"]["available"]]
    result = {"available_episodes": len(timed), "episodes": len(rows)}
    for name in TIMING_FIELDS:
        values = [float(row[name]) for row in timed if row[name] is not None]
        result[name] = {
            "count": len(values),
            "p50": _quantile(values, 0.50),
            "p95": _quantile(values, 0.95),
            "mean": None if not values else sum(values) / len(values),
        }
    return result


def _events(rows: Sequence[dict[str, Any]], eligible_ids: Mapping[str, set[str]]) -> dict[str, Any]:
    scored = [row for row in rows if row["status"] == "scored"]
    out = {}
    for event in EVENTS:
        observed = [r for r in scored if r["episode_id"] in eligible_ids[event]]
        reached = sum(row["events"][event] is not None for row in observed)
        out[event] = _rate(reached, len(observed))
    # Conditional rates preserve the process order rather than pretending that
    # an event has the same denominator as terminal success.
    chain = ("route", "first_grasp", "transport", "release", "terminal_hold")
    for previous, current in zip(chain, chain[1:]):
        eligible = [row for row in scored if row["events"][previous] is not None
                    and row["episode_id"] in eligible_ids[current]]
        out[f"{current}_given_{previous}"] = _rate(
            sum(row["events"][current] is not None for row in eligible), len(eligible)
        )
    return out


def _ood(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        if row["ood"]["is_ood"]:
            for axis in row["ood"]["axes"]:
                groups[axis].append(row)
    return {
        "all": _group_rates([row for row in rows if row["ood"]["is_ood"]], lambda r: r["condition"]),
        "by_axis": {
            axis: {
                "episodes": len(group),
                "status_counts": _status_counts(group),
                "strict": _outcome_rate(group, "strict"),
                "strict20": _outcome_rate(group, "strict20", followed=True),
                "relaxed": _outcome_rate(group, "relaxed"),
                "weak_success": _outcome_rate(group, "weak_success"),
            }
            for axis, group in sorted(groups.items())
        },
    }


def build_card(
    episodes: Iterable[Mapping[str, Any]],
    *,
    identity: Mapping[str, Any],
    source_artifacts: Sequence[Mapping[str, Any]] = (),
    manifest_task_keys: Sequence[str] | None = None,
    evidence: Mapping[str, Any] | None = None,
    event_eligibility: Mapping[str, Sequence[str]] | None = None,
) -> dict[str, Any]:
    """Build a deterministic canonical card from audited episode rows."""
    rows = [validate_episode(row, index=i) for i, row in enumerate(episodes)]
    _need(rows, "at least one episode is required")
    _need(isinstance(identity, Mapping), "identity must be an object")
    identity = dict(identity)
    for field in ("model", "backend", "run_id"):
        _text(identity.get(field), f"identity.{field} invalid")
    _need(isinstance(identity.get("native_vla_leaderboard"), bool),
          "identity.native_vla_leaderboard invalid")
    _need(isinstance(identity.get("official_aspire_score_claimed"), bool),
          "identity.official_aspire_score_claimed invalid")
    _need(isinstance(identity.get("sealed_holdout_touched"), bool),
          "identity.sealed_holdout_touched invalid")
    _need(not identity["sealed_holdout_touched"], "sealed holdout cannot enter a card")
    for name, value in identity.items():
        if name.endswith("_sha256"):
            _sha(value, f"identity.{name}")

    artifacts = []
    for i, artifact in enumerate(source_artifacts):
        _need(isinstance(artifact, Mapping) and set(artifact) == {"path", "sha256"},
              f"source_artifacts[{i}] fields drift")
        _text(artifact["path"], f"source_artifacts[{i}].path invalid")
        _sha(artifact["sha256"], f"source_artifacts[{i}].sha256 invalid")
        artifacts.append(dict(artifact))

    task_keys = None if manifest_task_keys is None else list(manifest_task_keys)
    if task_keys is not None:
        _need(len(task_keys) == len(set(task_keys)) and all(isinstance(x, str) and x for x in task_keys),
              "manifest_task_keys invalid")
    scored = [row for row in rows if row["status"] == "scored"]
    scored_ids = {r["episode_id"] for r in scored}
    eligible_ids = dict.fromkeys(EVENTS, scored_ids)
    if event_eligibility is not None:
        _need(set(event_eligibility) == set(EVENTS), "incomplete event eligibility")
        _need(len({r["episode_id"] for r in rows}) == len(rows), "duplicate episode ids")
        for event, values in event_eligibility.items():
            ids = set(values)
            _need(ids <= scored_ids and len(ids) == len(values), "invalid event eligibility")
            _need(all(r["episode_id"] in ids or r["events"][event] is None for r in rows),
                  "event outside eligibility")
            eligible_ids[event] = ids
    card = {
        "schema_version": SCHEMA_VERSION,
        "protocol": PROTOCOL,
        "identity": identity,
        "status_counts": _status_counts(rows),
        "coverage": {
            "episodes": len(rows),
            "scored_episodes": len(scored),
            "unique_suites": len({row["suite"] for row in scored}),
            "unique_tasks": len({(row["suite"], row["task_id"]) for row in scored}),
            "manifest_tasks": None if task_keys is None else len(task_keys),
            "manifest_task_coverage": None if task_keys is None else _rate(
                len({f"{row['suite']}::{row['task_id']}" for row in scored} & set(task_keys)),
                len(task_keys),
            ),
        },
        "outcomes": {
            "strict": _outcome_rate(rows, "strict"),
            "strict20": _outcome_rate(rows, "strict20", followed=True),
            "relaxed": _outcome_rate(rows, "relaxed"),
            "weak_success": _outcome_rate(rows, "weak_success"),
        },
        "process_events": _events(rows, eligible_ids),
        "timing": _timing(rows),
        "ood": _ood(rows),
        "by_condition": _group_rates(rows, lambda row: f"{row['split']}::{row['condition']}"),
        "source_artifacts": artifacts,
        "evidence": dict(evidence or {}),
    }
    if event_eligibility is not None:
        card["event_eligibility"] = {k: sorted(v) for k, v in eligible_ids.items()}
    card["card_sha256"] = digest(card)
    return card


def validate_card(card: Mapping[str, Any]) -> bool:
    _need(isinstance(card, Mapping), "card must be an object")
    _need(card.get("schema_version") == SCHEMA_VERSION, "schema version drift")
    _need(card.get("protocol") == PROTOCOL, "protocol drift")
    _sha(card.get("card_sha256"), "card_sha256")
    body = dict(card)
    recorded = body.pop("card_sha256")
    _need(recorded == digest(body), "card digest drift")
    _need(isinstance(card.get("status_counts"), Mapping), "status_counts missing")
    _need(set(card["status_counts"]) == set(STATUS), "status_counts fields drift")
    _need(all(isinstance(v, int) and v >= 0 for v in card["status_counts"].values()),
          "status_counts values invalid")
    _need(isinstance(card.get("coverage"), Mapping), "coverage missing")
    _need(isinstance(card.get("outcomes"), Mapping), "outcomes missing")
    for field in OUTCOMES:
        value = card["outcomes"].get(field)
        _need(isinstance(value, Mapping) and set(value) == {"numerator", "denominator", "rate"},
              f"outcome {field} malformed")
        _need(value["denominator"] >= value["numerator"] >= 0, f"outcome {field} count invalid")
        _need(value["rate"] is None or 0 <= value["rate"] <= 1, f"outcome {field} rate invalid")
    _need(isinstance(card.get("process_events"), Mapping), "process_events missing")
    _need(isinstance(card.get("timing"), Mapping), "timing missing")
    _need(isinstance(card.get("ood"), Mapping), "ood missing")
    _need(isinstance(card.get("by_condition"), Mapping), "by_condition missing")
    _need(isinstance(card.get("source_artifacts"), list), "source_artifacts missing")
    _need(isinstance(card.get("evidence"), Mapping), "evidence missing")
    return True


def load_jsonl(path: str | Path) -> list[dict[str, Any]]:
    path = Path(path)
    rows = []
    for index, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            raise CardError(f"invalid JSONL at line {index}") from exc
        rows.append(value)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--contract", action="store_true")
    mode.add_argument("--episodes", type=Path)
    parser.add_argument("--identity", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--manifest-task", action="append", default=[])
    args = parser.parse_args()
    if args.contract:
        print(json.dumps({
            "schema_version": SCHEMA_VERSION,
            "protocol": PROTOCOL,
            "statuses": sorted(STATUS),
            "splits": sorted(SPLITS),
            "events": list(EVENTS),
            "outcomes": list(OUTCOMES),
            "timing_fields": ["available", *TIMING_FIELDS],
            "score_boundary": {
                "nc_is_not_zero": True,
                "not_run_is_not_zero": True,
                "invalid_is_not_zero": True,
                "strict_is_primary": True,
            },
        }, indent=2, sort_keys=True))
        return
    if args.episodes is None or args.identity is None or args.out is None:
        parser.error("--episodes mode requires --identity and --out")
    identity = json.loads(args.identity.read_text(encoding="utf-8"))
    card = build_card(
        load_jsonl(args.episodes),
        identity=identity,
        manifest_task_keys=args.manifest_task or None,
    )
    validate_card(card)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(canonical_bytes(card) + b"\n")
    print(json.dumps({"status": "passed", "card_sha256": card["card_sha256"], "out": str(args.out)}))


if __name__ == "__main__":
    main()




