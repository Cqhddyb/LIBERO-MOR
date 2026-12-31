"""HomeParty-informed, score-free RUA benchmark protocol gates.

This module does not run a policy, simulator, GPU job, or external service.  It
turns four public engineering lessons into benchmark-level, replayable gates:

* an RUA policy emits a continuous, named full-body action vector;
* a single fresh camera/observation snapshot is shared by all writers per tick;
* camera acquisition, policy calls, delegation and dispatch are all charged to
  one control clock;
* external-policy lifecycle, permissions, reset accounting, instance isolation
  and compatibility failures are recorded explicitly rather than hidden in a
  success-rate denominator.

The contract is deliberately stricter than an adapter smoke test.  A trace can
only become score-eligible after an independent physical check and CPU/no-render
replay.  Interface success alone is never a model score.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
import math
from typing import Any, Mapping, Sequence

PROTOCOL = "vla-diag-rua-benchmark-v2"
REVISION = "c354001"
SEALED_OBJECT_TASKS = frozenset({7, 8, 9})
CLOCK_COMPONENTS = ("acquisition_ms", "brain_ms", "cerebellum_ms", "dispatch_ms")
ALLOWED_COMPATIBILITY = frozenset({"pass", "NC", "error"})


class ProtocolError(ValueError):
    """Raised when an external RUA trace violates the benchmark contract."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise ProtocolError(message)


def _canonical(value: Any) -> bytes:
    return json.dumps(value, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def digest(value: Any) -> str:
    raw = value if isinstance(value, bytes) else _canonical(value)
    return sha256(raw).hexdigest()


def _finite(value: Any, name: str) -> float:
    _need(isinstance(value, (int, float)) and not isinstance(value, bool),
          f"{name} must be numeric")
    out = float(value)
    _need(math.isfinite(out), f"{name} must be finite")
    return out


def _nonnegative(value: Any, name: str) -> float:
    out = _finite(value, name)
    _need(out >= 0, f"{name} must be non-negative")
    return out


def _text(value: Any, name: str) -> str:
    _need(isinstance(value, str) and value != "", f"{name} must be non-empty text")
    return value


def _task_is_sealed(task: Mapping[str, Any]) -> bool:
    return (task.get("suite") == "libero_object" and
            task.get("task_id") in SEALED_OBJECT_TASKS)


@dataclass(frozen=True)
class ContinuousActionSpec:
    """A named, continuous action schema; skill IDs are not an action space."""

    channel_names: tuple[str, ...]
    low: tuple[float, ...]
    high: tuple[float, ...]
    dtype: str = "float32"
    representation: str = "continuous_vector"

    def __post_init__(self) -> None:
        _need(1 <= len(self.channel_names) <= 256, "invalid action dimension")
        _need(len(set(self.channel_names)) == len(self.channel_names),
              "action channels must be unique")
        _need(all(isinstance(name, str) and name for name in self.channel_names),
              "action channel names must be non-empty")
        _need(len(self.low) == len(self.channel_names) and
              len(self.high) == len(self.channel_names),
              "action bounds dimension mismatch")
        _need(self.dtype == "float32", "RUA actions must be float32")
        _need(self.representation == "continuous_vector",
              "RUA actions must be continuous vectors")
        for i, (lo, hi) in enumerate(zip(self.low, self.high)):
            _need(math.isfinite(float(lo)) and math.isfinite(float(hi)),
                  f"non-finite bounds at {i}")
            _need(float(lo) <= float(hi), f"invalid bounds at {i}")

    @property
    def dimension(self) -> int:
        return len(self.channel_names)

    def as_dict(self) -> dict[str, Any]:
        return {
            "channel_names": list(self.channel_names),
            "low": list(self.low),
            "high": list(self.high),
            "dtype": self.dtype,
            "representation": self.representation,
        }

    @property
    def sha256(self) -> str:
        return digest(self.as_dict())


def validate_continuous_action(action: Any, spec: ContinuousActionSpec) -> tuple[float, ...]:
    """Validate a full-body vector without coercing a skill or primitive ID."""
    if isinstance(action, Mapping):
        forbidden = {"skill", "skill_id", "primitive", "action_name"}
        _need(not (forbidden & set(action)),
              "skill-only/primitive action is not admissible")
        if "vector" in action:
            action = action["vector"]
        else:
            raise ProtocolError("action mapping must contain a continuous vector")
    _need(isinstance(action, (list, tuple)) and not isinstance(action, (str, bytes)),
          "action must be a continuous sequence")
    _need(len(action) == spec.dimension, "action dimension mismatch")
    out: list[float] = []
    for i, raw in enumerate(action):
        value = _finite(raw, f"action[{i}]")
        _need(float(spec.low[i]) <= value <= float(spec.high[i]),
              f"action[{i}] outside bounds")
        out.append(value)
    return tuple(out)


@dataclass(frozen=True)
class CameraBudgetSpec:
    """Per-tick camera policy that is part of the matched benchmark cell."""

    mode: str = "one_capture_shared_packet"
    max_physical_reads_per_tick: int = 1
    count_acquisition_in_control_clock: bool = True

    def __post_init__(self) -> None:
        _need(self.mode in {"one_capture_shared_packet", "declared_multi_capture"},
              "unknown camera cache policy")
        _need(type(self.max_physical_reads_per_tick) is int and
              self.max_physical_reads_per_tick >= 1,
              "invalid camera read budget")
        if self.mode == "one_capture_shared_packet":
            _need(self.max_physical_reads_per_tick == 1,
                  "one_capture_shared_packet allows exactly one physical read")
        _need(self.count_acquisition_in_control_clock,
              "camera acquisition must be charged to control clock")

    def as_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "max_physical_reads_per_tick": self.max_physical_reads_per_tick,
            "count_acquisition_in_control_clock": self.count_acquisition_in_control_clock,
        }

    @property
    def sha256(self) -> str:
        return digest(self.as_dict())


def validate_camera_ledger(ledger: Mapping[str, Any], *, tick: int,
                           spec: CameraBudgetSpec) -> dict[str, Any]:
    """Check that cache hits do not hide extra physical camera reads."""
    _need(type(tick) is int and tick >= 0, "invalid tick")
    _need(isinstance(ledger, Mapping), "camera ledger must be a mapping")
    _need(ledger.get("tick") == tick, "camera ledger tick mismatch")
    reads = ledger.get("physical_reads")
    hits = ledger.get("cache_hits")
    requests = ledger.get("read_requests")
    _need(type(reads) is int and reads >= 0, "invalid physical camera read count")
    _need(type(hits) is int and hits >= 0, "invalid camera cache hit count")
    _need(type(requests) is int and requests >= 1, "invalid camera request count")
    _need(reads <= spec.max_physical_reads_per_tick,
          "physical camera read budget exceeded")
    _need(reads + hits >= requests,
          "camera requests are not accounted for by reads/cache hits")
    _need(isinstance(ledger.get("capture_id"), str) and ledger["capture_id"],
          "missing capture_id")
    frame_ids = ledger.get("frame_ids", [])
    _need(isinstance(frame_ids, list) and frame_ids,
          "camera ledger must name at least one frame")
    _need(len(set(frame_ids)) == 1,
          "consumers observed different camera frames")
    _need(ledger.get("charged_to_control_clock") is True,
          "camera acquisition is missing from control clock")
    return {
        "tick": tick,
        "physical_reads": reads,
        "cache_hits": hits,
        "read_requests": requests,
        "capture_id": ledger["capture_id"],
        "frame_id": frame_ids[0],
        "cache_policy_sha256": spec.sha256,
    }


def validate_shared_observation(packet: Mapping[str, Any], *, instance_id: str,
                                tick: int, observation_schema_sha256: str,
                                allowed_keys: Sequence[str],
                                camera_spec: CameraBudgetSpec) -> dict[str, Any]:
    """Validate one immutable snapshot shared by brain and cerebellum."""
    _need(packet.get("instance_id") == instance_id, "observation instance mismatch")
    _need(packet.get("tick") == tick, "observation tick mismatch")
    for field in ("source_stamp", "snapshot_id", "observation_schema_sha256"):
        _text(packet.get(field), field)
    _need(packet["observation_schema_sha256"] == observation_schema_sha256,
          "observation schema digest mismatch")
    available = packet.get("available_keys")
    _need(isinstance(available, list) and
          all(isinstance(key, str) for key in available),
          "invalid observation key list")
    _need(set(available).issubset(set(allowed_keys)),
          "worker requested an observation key outside the allowlist")
    consumers = packet.get("consumers")
    _need(isinstance(consumers, Mapping), "missing observation consumers")
    _need(set(consumers) == {"brain", "cerebellum"},
          "brain and cerebellum must share the same observation packet")
    for role, receipt in consumers.items():
        _need(isinstance(receipt, Mapping), f"invalid {role} observation receipt")
        for field in ("snapshot_id", "source_stamp", "instance_id", "tick"):
            _need(receipt.get(field) == packet[field] if field != "instance_id"
                  else receipt.get(field) == instance_id,
                  f"{role} received a different {field}")
    camera = validate_camera_ledger(packet.get("camera", {}), tick=tick,
                                    spec=camera_spec)
    return {
        "instance_id": instance_id,
        "tick": tick,
        "source_stamp": packet["source_stamp"],
        "snapshot_id": packet["snapshot_id"],
        "available_keys": tuple(available),
        "camera": camera,
    }


def validate_clock_breakdown(clock: Mapping[str, Any]) -> dict[str, float]:
    """Require all policy/delegation/dispatch time in the reported budget."""
    _need(isinstance(clock, Mapping), "clock breakdown must be a mapping")
    values: dict[str, float] = {}
    for component in CLOCK_COMPONENTS:
        values[component] = _nonnegative(clock.get(component), component)
    measured = _nonnegative(clock.get("control_ms"), "control_ms")
    summed = sum(values.values())
    _need(measured + 1e-6 >= summed,
          "control_ms undercounts acquisition/policy/dispatch time")
    _need(clock.get("clock_basis") == "acquisition+brain+cerebellum+dispatch",
          "clock basis drift")
    return {**values, "control_ms": measured}


@dataclass(frozen=True)
class ExternalPolicyManifest:
    """Pinned, score-free description of a Policy(BasePolicy)-shaped worker."""

    entrypoint: str
    policy_class: str
    base_class: str
    runtime_revision: str
    policy_revision: str
    observation_keys: tuple[str, ...]
    observation_schema_sha256: str
    action_schema_sha256: str
    camera_policy_sha256: str
    service_endpoints_sha256: str
    reset_policy: str = "budget_monotone_same_seed_replay"

    def __post_init__(self) -> None:
        _need(self.entrypoint == "policy.py", "external RUA entrypoint must be policy.py")
        _need(self.policy_class == "Policy" and self.base_class == "BasePolicy",
              "policy must declare Policy(BasePolicy)")
        for name in ("runtime_revision", "policy_revision", "observation_schema_sha256",
                     "action_schema_sha256", "camera_policy_sha256",
                     "service_endpoints_sha256"):
            value = getattr(self, name)
            _text(value, name)
        _need(len(self.observation_schema_sha256) == 64 and
              len(self.action_schema_sha256) == 64 and
              len(self.camera_policy_sha256) == 64 and
              len(self.service_endpoints_sha256) == 64,
              "manifest digests must be SHA-256")
        _need(self.observation_keys and
              len(set(self.observation_keys)) == len(self.observation_keys),
              "manifest observation keys must be unique")
        _need(self.reset_policy == "budget_monotone_same_seed_replay",
              "reset policy must not restore budget")

    def as_dict(self) -> dict[str, Any]:
        return {
            "entrypoint": self.entrypoint,
            "policy_class": self.policy_class,
            "base_class": self.base_class,
            "runtime_revision": self.runtime_revision,
            "policy_revision": self.policy_revision,
            "observation_keys": list(self.observation_keys),
            "observation_schema_sha256": self.observation_schema_sha256,
            "action_schema_sha256": self.action_schema_sha256,
            "camera_policy_sha256": self.camera_policy_sha256,
            "service_endpoints_sha256": self.service_endpoints_sha256,
            "reset_policy": self.reset_policy,
        }

    @property
    def sha256(self) -> str:
        return digest(self.as_dict())


def validate_lifecycle(events: Sequence[Mapping[str, Any]], *, max_ticks: int,
                       wall_budget_ms: int) -> dict[str, Any]:
    """Validate reset/step accounting without treating declarations as scores."""
    _need(isinstance(events, Sequence) and not isinstance(events, (str, bytes)),
          "lifecycle must be a sequence")
    remaining = float(wall_budget_ms)
    steps = 0
    resets = 0
    unknown = False
    last_tick = -1
    for event in events:
        _need(isinstance(event, Mapping), "lifecycle event must be a mapping")
        kind = event.get("kind")
        _need(kind in {"reset", "step", "terminal"}, "unknown lifecycle event")
        before = _nonnegative(event.get("remaining_budget_before"),
                              "remaining_budget_before")
        after = _nonnegative(event.get("remaining_budget_after"),
                             "remaining_budget_after")
        _need(after <= before + 1e-6, "reset/step may not restore budget")
        _need(before <= remaining + 1e-6, "lifecycle budget exceeds run budget")
        remaining = after
        if kind == "reset":
            resets += 1
            _need(event.get("same_seed") is True,
                  "benchmark reset must declare same_seed replay semantics")
        elif kind == "step":
            tick = event.get("tick")
            _need(type(tick) is int and tick == last_tick + 1,
                  "step ticks must be contiguous")
            last_tick = tick
            steps += 1
            _need(steps <= max_ticks, "control step budget exceeded")
            if event.get("execution_status") == "unknown_execution":
                unknown = True
        else:
            _need(event.get("execution_status") in
                  {"executed", "unknown_execution", "rejected"},
                  "invalid terminal execution status")
            unknown = unknown or event.get("execution_status") == "unknown_execution"
    _need(events and events[-1].get("kind") == "terminal",
          "lifecycle must end with a terminal receipt")
    return {"steps": steps, "resets": resets, "remaining_budget_ms": remaining,
            "unknown_execution": unknown}


def validate_task_binding(task: Mapping[str, Any]) -> str:
    """Validate a task key before any external worker can be launched."""
    _need(isinstance(task, Mapping), "task binding must be a mapping")
    _need(set(task) == {"suite", "task_id", "seed_index", "init_state_id"},
          "task binding fields drift")
    _text(task.get("suite"), "suite")
    for name in ("task_id", "seed_index", "init_state_id"):
        _need(type(task[name]) is int and task[name] >= 0, f"invalid {name}")
    _need(not _task_is_sealed(task),
          "libero_object tasks 7--9 are permanently sealed")
    return digest(dict(task))


def validate_instance_trace(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Check that concurrent RUA instances never share source identity."""
    _need(isinstance(records, Sequence) and not isinstance(records, (str, bytes)),
          "instance trace must be a sequence")
    per_instance: dict[str, list[int]] = {}
    request_ids: set[str] = set()
    source_stamps: set[str] = set()
    snapshot_by_instance: dict[str, set[str]] = {}
    for record in records:
        _need(isinstance(record, Mapping), "instance record must be a mapping")
        instance = _text(record.get("instance_id"), "instance_id")
        source = _text(record.get("source_stamp"), "source_stamp")
        snapshot = _text(record.get("snapshot_id"), "snapshot_id")
        request = _text(record.get("request_id"), "request_id")
        tick = record.get("tick")
        _need(type(tick) is int and tick >= 0, "invalid instance tick")
        _need(request not in request_ids, "request_id reused across instances")
        _need(source not in source_stamps, "source_stamp reused across instances/ticks")
        request_ids.add(request)
        source_stamps.add(source)
        ticks = per_instance.setdefault(instance, [])
        _need(tick not in ticks, "instance tick repeated")
        ticks.append(tick)
        snapshot_by_instance.setdefault(instance, set()).add(snapshot)
    for instance, ticks in per_instance.items():
        _need(sorted(ticks) == list(range(len(ticks))),
              f"non-contiguous ticks for {instance}")
    instances = list(per_instance)
    for i, left in enumerate(instances):
        for right in instances[i + 1:]:
            _need(snapshot_by_instance[left].isdisjoint(snapshot_by_instance[right]),
                  "snapshot_id collision across instances")
    return {"instance_count": len(instances),
            "ticks_by_instance": {key: len(value) for key, value in per_instance.items()},
            "request_count": len(request_ids)}


def compatibility_receipt(*, action_spec: ContinuousActionSpec,
                          observed_action_schema_sha256: str,
                          observation_schema_sha256: str,
                          expected_observation_schema_sha256: str,
                          camera_policy_sha256: str,
                          expected_camera_policy_sha256: str) -> dict[str, Any]:
    """Return NC rather than zero when an adapter cannot represent the contract."""
    reasons: list[str] = []
    if observed_action_schema_sha256 != action_spec.sha256:
        reasons.append("action_schema_mismatch")
    if observation_schema_sha256 != expected_observation_schema_sha256:
        reasons.append("observation_schema_mismatch")
    if camera_policy_sha256 != expected_camera_policy_sha256:
        reasons.append("camera_policy_mismatch")
    status = "pass" if not reasons else "NC"
    return {
        "status": status,
        "reasons": reasons,
        "score_value": None if status != "pass" else "pending_independent_check",
        "score_eligible": status == "pass",
    }


def admit_score(*, trace_valid: bool, compatibility_status: str,
                physical_check_passed: bool, cpu_replay_passed: bool,
                unknown_execution: bool, sealed_holdout_touched: bool) -> dict[str, Any]:
    """Score boundary for future trials; no numeric score is produced here."""
    _need(compatibility_status in ALLOWED_COMPATIBILITY,
          "invalid compatibility status")
    reasons: list[str] = []
    if not trace_valid:
        reasons.append("trace_invalid")
    if compatibility_status != "pass":
        reasons.append("compatibility_not_pass")
    if not physical_check_passed:
        reasons.append("independent_physical_check_missing")
    if not cpu_replay_passed:
        reasons.append("cpu_replay_missing")
    if unknown_execution:
        reasons.append("unknown_execution_not_scoreable")
    if sealed_holdout_touched:
        reasons.append("sealed_holdout_touched")
    eligible = not reasons
    return {
        "score_eligible": eligible,
        "reasons": reasons,
        "score": None,
        "score_boundary": {
            "physical_trials": 0,
            "model_scores": 0,
            "official_score_claimed": False,
        },
    }


def compare_cells(a: Mapping[str, Any], b: Mapping[str, Any]) -> dict[str, Any]:
    """Matched-cell comparator; cache and lifecycle policies are first-class."""
    fields = (
        "task_key", "observation_schema_sha256", "action_schema_sha256",
        "camera_policy_sha256", "runtime_revision", "wall_budget_ms",
        "max_ticks", "rate_hz",
    )
    reasons = [f"{field}_mismatch" for field in fields if a.get(field) != b.get(field)]
    return {"comparable": not reasons, "reasons": reasons}


__all__ = [
    "ALLOWED_COMPATIBILITY", "CLOCK_COMPONENTS", "ContinuousActionSpec",
    "CameraBudgetSpec", "ExternalPolicyManifest", "ProtocolError", "admit_score",
    "compare_cells", "compatibility_receipt", "digest", "validate_camera_ledger",
    "validate_instance_trace", "validate_task_binding",
    "validate_clock_breakdown", "validate_continuous_action", "validate_lifecycle",
    "validate_shared_observation",
]
