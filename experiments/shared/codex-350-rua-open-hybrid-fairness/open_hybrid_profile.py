"""Score-free Open-RUA Hybrid contract and fairness gates.

This module is a host-side, pure-Python contract layer.  It accepts the
continuous action stream used by an external RUA worker, but it never scores
an episode and never trusts a worker declaration as physical success.  The
four tracks make the ownership boundary explicit:

* direct: the brain writes every tick;
* delegated: the cerebellum/skill worker writes every tick;
* hybrid_commit: the brain chooses the writer at a block opening;
* hybrid_reclaim: a later block may be reclaimed, but an issued action is
  never retroactively cancelled.

The implementation intentionally contains no simulator, model loader, GPU
selection, or third-party policy import.  It is safe to run as an adapter
preflight before a real physical trial is separately registered.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
import math
from typing import Any, Iterable, Mapping, Sequence

PROTOCOL = "vla-diag-open-rua-hybrid-v1"
REVISION = "c350001"
TRACKS = ("direct", "delegated", "hybrid_commit", "hybrid_reclaim")
WRITERS = ("brain", "cerebellum")
EXECUTION_STATUSES = ("executed", "unknown_execution", "rejected")


class ContractError(ValueError):
    """Raised when a worker or host receipt is not admissible."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise ContractError(message)


def _canonical(value: Any) -> bytes:
    return json.dumps(value, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def digest(value: Any) -> str:
    raw = value if isinstance(value, bytes) else _canonical(value)
    return sha256(raw).hexdigest()


def _finite_number(value: Any, name: str) -> float:
    _need(isinstance(value, (int, float)) and not isinstance(value, bool),
          f"{name} must be numeric")
    number = float(value)
    _need(math.isfinite(number), f"{name} must be finite")
    return number


def normalize_action(action: Sequence[Any], schema: Mapping[str, Any]) -> tuple[float, ...]:
    """Validate a continuous action vector without lossy skill-id coercion."""
    _need(isinstance(action, (list, tuple)), "action must be a sequence")
    dim = schema.get("dimension")
    _need(type(dim) is int and 1 <= dim <= 256, "invalid action dimension")
    _need(schema.get("representation") == "continuous_vector",
          "only continuous_vector actions are admissible")
    _need(schema.get("dtype") == "float32", "action dtype must be float32")
    _need(len(action) == dim, "action dimension mismatch")
    low = schema.get("low")
    high = schema.get("high")
    _need(isinstance(low, list) and isinstance(high, list),
          "action bounds must be lists")
    _need(len(low) == dim and len(high) == dim, "action bounds mismatch")
    out: list[float] = []
    for index, raw in enumerate(action):
        value = _finite_number(raw, f"action[{index}]")
        lo = _finite_number(low[index], f"low[{index}]")
        hi = _finite_number(high[index], f"high[{index}]")
        _need(lo <= hi, f"invalid bounds at {index}")
        _need(lo <= value <= hi, f"action[{index}] outside bounds")
        out.append(value)
    return tuple(out)


def _task_key(task: Mapping[str, Any]) -> str:
    required = {"suite", "task_id", "seed_index", "init_state_id"}
    _need(set(task) == required, "task binding fields drift")
    _need(isinstance(task["suite"], str) and task["suite"], "invalid suite")
    for key in ("task_id", "seed_index", "init_state_id"):
        _need(type(task[key]) is int and task[key] >= 0, f"invalid {key}")
    if task["suite"] == "libero_object" and task["task_id"] in {7, 8, 9}:
        raise ContractError("libero_object tasks 7--9 are permanently sealed")
    return digest(dict(task))


def _nonnegative(value: Any, name: str) -> float:
    number = _finite_number(value, name)
    _need(number >= 0, f"{name} must be non-negative")
    return number


@dataclass(frozen=True)
class HybridProfile:
    """Immutable fairness profile for one matched RUA evaluation cell."""

    task: Mapping[str, Any]
    manifest_sha256: str
    track: str
    action_schema: Mapping[str, Any]
    observation_keys: tuple[str, ...]
    observation_schema_sha256: str
    action_schema_sha256: str
    rate_hz: int
    block_ticks: int
    max_ticks: int
    wall_budget_ms: int
    clock_basis: str = "acquire+brain+cerebellum+dispatch"
    call_schedule: str = "serial"
    cache_policy: str = "one_capture_shared_packet"

    def __post_init__(self) -> None:
        _task_key(self.task)
        _need(isinstance(self.manifest_sha256, str) and
              len(self.manifest_sha256) == 64, "invalid manifest digest")
        _need(self.track in TRACKS, "unknown RUA track")
        _need(isinstance(self.observation_keys, tuple) and
              all(isinstance(key, str) and key for key in self.observation_keys),
              "invalid observation keys")
        _need(isinstance(self.observation_schema_sha256, str) and
              len(self.observation_schema_sha256) == 64,
              "invalid observation schema digest")
        _need(isinstance(self.action_schema_sha256, str) and
              len(self.action_schema_sha256) == 64,
              "invalid action schema digest")
        for value, name in ((self.rate_hz, "rate_hz"),
                            (self.block_ticks, "block_ticks"),
                            (self.max_ticks, "max_ticks"),
                            (self.wall_budget_ms, "wall_budget_ms")):
            _need(type(value) is int and value > 0, f"invalid {name}")
        _need(self.block_ticks <= self.max_ticks, "block exceeds episode budget")
        _need(self.clock_basis == "acquire+brain+cerebellum+dispatch",
              "control clock must include both actors and dispatch")
        _need(self.call_schedule in ("serial", "parallel"), "invalid call schedule")
        _need(self.cache_policy == "one_capture_shared_packet",
              "RUA comparison requires one fresh shared packet per tick")
        # Reuse normalize_action for the action schema and reject skill-only
        # interfaces before any trial can be dispatched.
        normalize_action([0.0] * int(self.action_schema.get("dimension", 0)),
                         self.action_schema)

    @property
    def task_key(self) -> str:
        return _task_key(self.task)

    @property
    def budget_key(self) -> tuple[int, int, int, str, str]:
        return (self.rate_hz, self.block_ticks, self.max_ticks,
                self.clock_basis, self.call_schedule)

    def public(self) -> dict[str, Any]:
        return {
            "protocol": PROTOCOL,
            "revision": REVISION,
            "task": dict(self.task),
            "manifest_sha256": self.manifest_sha256,
            "track": self.track,
            "action_schema": dict(self.action_schema),
            "observation_keys": list(self.observation_keys),
            "observation_schema_sha256": self.observation_schema_sha256,
            "action_schema_sha256": self.action_schema_sha256,
            "rate_hz": self.rate_hz,
            "block_ticks": self.block_ticks,
            "max_ticks": self.max_ticks,
            "wall_budget_ms": self.wall_budget_ms,
            "clock_basis": self.clock_basis,
            "call_schedule": self.call_schedule,
            "cache_policy": self.cache_policy,
        }


def _proposal_map(proposals: Iterable[Mapping[str, Any]]) -> dict[str, Mapping[str, Any]]:
    result: dict[str, Mapping[str, Any]] = {}
    for proposal in proposals:
        _need(isinstance(proposal, Mapping), "proposal must be a mapping")
        actor = proposal.get("actor")
        _need(actor in WRITERS, "unknown proposal actor")
        _need(actor not in result, "duplicate proposal actor")
        result[actor] = proposal
    _need(set(result) == set(WRITERS), "both brain and cerebellum proposals are required")
    return result


def validate_tick(tick: Mapping[str, Any], profile: HybridProfile) -> dict[str, Any]:
    """Validate one host-owned tick and return a normalized copy.

    A tick with an unknown execution status is intentionally valid as a
    *receipt* but never valid as a score row.  Callers must preserve it and
    must not retry it.
    """
    required = {"tick", "request_id", "observation", "proposals", "writer",
                "action", "action_digest", "admitted_steps", "executed_steps",
                "execution_status", "clock"}
    _need(set(tick) == required, "tick fields drift")
    _need(type(tick["tick"]) is int and 0 <= tick["tick"] < profile.max_ticks,
          "invalid tick index")
    _need(isinstance(tick["request_id"], str) and tick["request_id"],
          "missing request id")
    observation = tick["observation"]
    _need(isinstance(observation, Mapping), "observation must be a mapping")
    _need(observation.get("capture_count") == 1,
          "exactly one fresh capture is required per tick")
    _need(observation.get("fresh") is True, "stale observation")
    _need(observation.get("frame_index") == tick["tick"], "frame index drift")
    instance_id = observation.get("instance_id")
    _need(isinstance(instance_id, str) and instance_id,
          "missing instance id")
    source_stamp = observation.get("source_stamp")
    _need(isinstance(source_stamp, Mapping), "missing observation source stamp")
    _need(source_stamp.get("instance_id") == instance_id and
          source_stamp.get("tick") == tick["tick"],
          "observation source stamp drift")
    snapshot_id = observation.get("snapshot_id")
    _need(isinstance(snapshot_id, str) and snapshot_id, "missing snapshot id")
    _need(observation.get("brain_snapshot_id") == snapshot_id and
          observation.get("cerebellum_snapshot_id") == snapshot_id,
          "actors did not receive the same observation packet")
    _need(tuple(observation.get("keys", ())) == profile.observation_keys,
          "observation permissions drift")
    proposals = _proposal_map(tick["proposals"])
    action = normalize_action(tick["action"], profile.action_schema)
    _need(tick["action_digest"] == digest(list(action)), "action digest drift")
    writer = tick["writer"]
    _need(writer in WRITERS, "invalid writer")
    chosen = proposals[writer]
    _need(chosen.get("action_digest") == tick["action_digest"],
          "written action was not proposed by the selected writer")
    _need(tick["admitted_steps"] == 1, "one action must be admitted per tick")
    _need(tick["executed_steps"] in (0, 1), "invalid executed step count")
    _need(tick["execution_status"] in EXECUTION_STATUSES, "invalid execution status")
    if tick["execution_status"] == "executed":
        _need(tick["executed_steps"] == 1, "executed receipt lacks one step")
    else:
        _need(tick["executed_steps"] == 0,
              "unknown/rejected execution cannot claim a step")
    clock = tick["clock"]
    _need(isinstance(clock, Mapping), "clock must be a mapping")
    fields = ("capture_ms", "brain_ms", "cerebellum_ms", "dispatch_ms", "control_ms")
    for field in fields:
        _nonnegative(clock.get(field), field)
    minimum = (clock["capture_ms"] + clock["brain_ms"] +
               clock["cerebellum_ms"] + clock["dispatch_ms"])
    if profile.call_schedule == "serial":
        _need(clock["control_ms"] + 1e-9 >= minimum,
              "control clock under-counts serial actor calls")
    else:
        minimum_parallel = (clock["capture_ms"] +
                            max(clock["brain_ms"], clock["cerebellum_ms"]) +
                            clock["dispatch_ms"])
        _need(clock["control_ms"] + 1e-9 >= minimum_parallel,
              "control clock under-counts parallel actor calls")
    normalized = dict(tick)
    normalized["action"] = list(action)
    normalized["proposals"] = [dict(proposals[actor]) for actor in WRITERS]
    normalized["observation"] = dict(observation)
    normalized["clock"] = dict(clock)
    return normalized


def compare_profiles(a: HybridProfile, b: HybridProfile) -> dict[str, Any]:
    """Return a score-free comparability decision for two matched tracks."""
    reasons: list[str] = []
    if a.task_key != b.task_key:
        reasons.append("task_binding_mismatch")
    if a.manifest_sha256 != b.manifest_sha256:
        reasons.append("manifest_mismatch")
    if a.observation_schema_sha256 != b.observation_schema_sha256:
        reasons.append("observation_schema_mismatch")
    if a.action_schema_sha256 != b.action_schema_sha256:
        reasons.append("action_schema_mismatch")
    if a.budget_key != b.budget_key:
        reasons.append("budget_or_clock_mismatch")
    if a.wall_budget_ms != b.wall_budget_ms:
        reasons.append("wall_budget_mismatch")
    if a.cache_policy != b.cache_policy:
        reasons.append("cache_policy_mismatch")
    if a.track == b.track:
        reasons.append("same_track")
    return {"comparable": not reasons, "reasons": reasons}


def validate_trace(trace: Sequence[Mapping[str, Any]],
                   profile: HybridProfile) -> list[dict[str, Any]]:
    """Validate a complete trace, including block-level ownership semantics."""
    _need(isinstance(trace, Sequence), "trace must be a sequence")
    _need(len(trace) == profile.max_ticks, "incomplete_trace")
    normalized: list[dict[str, Any]] = []
    for expected_tick, row in enumerate(trace):
        checked = validate_tick(row, profile)
        _need(checked["tick"] == expected_tick, "tick order drift")
        normalized.append(checked)
    writers = [row["writer"] for row in normalized]
    instances = [row["observation"]["instance_id"] for row in normalized]
    _need(len(set(instances)) == 1, "instance_scope_drift")
    if profile.track == "direct":
        _need(all(writer == "brain" for writer in writers),
              "direct track contains a cerebellum write")
    elif profile.track == "delegated":
        _need(all(writer == "cerebellum" for writer in writers),
              "delegated track contains a brain write")
    else:
        # A writer change is legal only at the start of a declared block. The
        # explicit index avoids inferring a boundary from the writer value
        # itself, which may repeat across multiple blocks.
        for index in range(1, len(writers)):
            if writers[index] != writers[index - 1]:
                _need(index % profile.block_ticks == 0,
                      "writer switch occurred inside a block")
    return normalized


def score_eligibility(trace: Sequence[Mapping[str, Any]], *, profile: HybridProfile,
                      independent_check_passed: bool) -> dict[str, Any]:
    """Decide whether a trace is admissible for a future physical scorer.

    The adapter never turns this decision into a score.  Even a fully valid
    trace retains a zero score boundary until the separately registered
    physical Check and replay pipeline accepts it.
    """
    reasons: list[str] = []
    normalized: list[dict[str, Any]] = []
    try:
        normalized = validate_trace(trace, profile)
    except ContractError as exc:
        reasons.append(str(exc))
        # Preserve any row-local execution evidence that can be inspected by
        # the independent auditor, but do not let it create a partial score.
        for row in trace if isinstance(trace, Sequence) else ():
            try:
                normalized.append(validate_tick(row, profile))
            except ContractError:
                pass
    if any(row["execution_status"] != "executed" for row in normalized):
        reasons.append("unknown_or_rejected_execution")
    if not independent_check_passed:
        reasons.append("independent_check_missing")
    unique_reasons = list(dict.fromkeys(reasons))
    return {
        "eligible": not unique_reasons,
        "reasons": unique_reasons,
        "score_boundary": {
            "physical_trials": 0,
            "model_scores": 0,
            "official_aspire_score_claimed": False,
        },
    }


def contract() -> dict[str, Any]:
    return {
        "protocol": PROTOCOL,
        "revision": REVISION,
        "tracks": list(TRACKS),
        "writers": list(WRITERS),
        "continuous_action_required": True,
        "cache_policy": "one_capture_shared_packet",
        "clock_basis": "acquire+brain+cerebellum+dispatch",
        "unknown_execution_policy": "preserve_and_do_not_retry",
        "independent_scorer": "vla-diag-physical-check",
        "score_boundary": {
            "physical_trials": 0,
            "model_scores": 0,
            "official_aspire_score_claimed": False,
        },
    }


if __name__ == "__main__":
    print(json.dumps(contract(), indent=2, sort_keys=True))
