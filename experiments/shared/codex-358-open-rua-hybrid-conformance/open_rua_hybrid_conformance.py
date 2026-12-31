"""Execution-facing conformance for an Open-RUA Hybrid policy.

This is a score-free host contract, not a simulator or a model runner.  It
makes the pieces that a third-party ``Policy(BasePolicy)`` adapter must expose
machine-checkable before a physical trial is even considered:

* ASPIRE-shaped Playground/Exam lifecycle and monotone wall budget;
* one fresh camera packet shared by brain and cerebellum on every tick;
* continuous full-body action vectors (never skill IDs as hidden actions);
* explicit brain -> cerebellum delegation and cerebellum -> brain hand-back;
* end-to-end acquisition/brain/cerebellum/dispatch accounting;
* unknown execution as a terminal, non-retryable, non-scoreable state; and
* matched Direct/Hybrid cell comparison with no hidden interface advantage.

The checker deliberately never computes a task success score.  Physical
verification and CPU/no-render replay remain separate admission gates.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import argparse
import json
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

PROTOCOL = "vla-diag-open-rua-hybrid-conformance-v1"
MODES = frozenset({"playground", "exam"})
COMPATIBILITY = frozenset({"pass", "NC", "error"})
EXECUTION = frozenset({"executed", "unknown_execution", "rejected"})
TERMINAL_OPERATIONS = frozenset({"done", "give_up", "unknown_execution", "rejected"})
LIFECYCLE_OPERATIONS = frozenset({
    "append", "revise", "repeat", "done", "give_up", "unknown_execution", "rejected"
})
CLOCK_COMPONENTS = ("acquisition_ms", "brain_ms", "cerebellum_ms", "dispatch_ms")
HEX = frozenset("0123456789abcdef")
SEALED_OBJECT_TASKS = frozenset({7, 8, 9})


class ConformanceError(ValueError):
    """Raised when an external Open-RUA Hybrid trace is not admissible."""


def need(condition: bool, message: str) -> None:
    if not condition:
        raise ConformanceError(message)


def canonical(value: Any) -> bytes:
    try:
        return json.dumps(value, sort_keys=True, ensure_ascii=False,
                          allow_nan=False, separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ConformanceError(f"not canonical JSON: {exc}") from exc


def digest(value: Any) -> str:
    raw = value if isinstance(value, bytes) else canonical(value)
    return sha256(raw).hexdigest()


def text(value: Any, name: str) -> str:
    need(isinstance(value, str) and bool(value.strip()) and "\x00" not in value,
         f"{name} must be non-empty text")
    return value


def sha256_text(value: Any, name: str) -> str:
    value = text(value, name)
    need(len(value) == 64 and all(ch in HEX for ch in value),
         f"{name} must be a lowercase SHA-256 digest")
    return value


def finite_nonnegative(value: Any, name: str) -> float:
    need(isinstance(value, (int, float)) and not isinstance(value, bool),
         f"{name} must be numeric")
    result = float(value)
    need(math.isfinite(result) and result >= 0, f"{name} must be finite and non-negative")
    return result


@dataclass(frozen=True)
class ActionSpec:
    channel_names: tuple[str, ...]
    low: tuple[float, ...]
    high: tuple[float, ...]
    dtype: str = "float32"
    representation: str = "continuous_vector"

    def __post_init__(self) -> None:
        need(1 <= len(self.channel_names) <= 256, "invalid action dimension")
        need(all(isinstance(x, str) and x.strip() for x in self.channel_names),
             "action channel names must be non-empty")
        need(len(set(self.channel_names)) == len(self.channel_names),
             "action channels must be unique")
        need(len(self.low) == len(self.channel_names) and
             len(self.high) == len(self.channel_names),
             "action bounds dimension mismatch")
        need(self.dtype == "float32", "Open-RUA Hybrid actions must be float32")
        need(self.representation == "continuous_vector",
             "Open-RUA Hybrid actions must be continuous vectors")
        for index, (lo, hi) in enumerate(zip(self.low, self.high)):
            need(all(type(x) in (int, float) and -3.4028234663852886e38 <= x <= 3.4028234663852886e38
                     for x in (lo, hi)), f"invalid float32 bound at {index}")
            need(float(lo) <= float(hi), f"action bound order drift at {index}")

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any]) -> "ActionSpec":
        vectors = ("channel_names", "low", "high")
        need(isinstance(value, Mapping) and set(value) == {*vectors, "dtype", "representation"}
             and all(isinstance(value[k], (list, tuple)) for k in vectors), "invalid action_spec")
        return cls(
            tuple(value.get("channel_names", ())),
            tuple(value.get("low", ())),
            tuple(value.get("high", ())),
            value.get("dtype", ""),
            value.get("representation", ""),
        )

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


def validate_action(action: Any, spec: ActionSpec) -> tuple[float, ...]:
    """Validate a continuous full-body action without coercing skill handles."""
    if isinstance(action, Mapping):
        forbidden = {"skill", "skill_id", "primitive", "action_name"}
        need(not forbidden.intersection(action),
             "skill-only/primitive action is not an Open-RUA action")
        need(set(action) == {"vector"}, "action mapping has unknown fields")
        action = action["vector"]
    need(isinstance(action, (list, tuple)) and not isinstance(action, (str, bytes)),
         "action must be a continuous sequence")
    need(len(action) == len(spec.channel_names), "action dimension mismatch")
    output: list[float] = []
    for index, raw in enumerate(action):
        if not isinstance(raw, (int, float)) or isinstance(raw, bool):
            raise ConformanceError(f"action[{index}] must be numeric")
        need(-3.4028234663852886e38 <= raw <= 3.4028234663852886e38,
             f"action[{index}] outside finite float32 range")
        value = float(raw)
        need(float(spec.low[index]) <= value <= float(spec.high[index]),
             f"action[{index}] outside bounds")
        output.append(value)
    return tuple(output)


def validate_action_spec_and_manifest(manifest: Mapping[str, Any],
                                      action_spec: ActionSpec,
                                      camera_spec: Mapping[str, Any]) -> dict[str, Any]:
    need(isinstance(manifest, Mapping), "external_policy manifest must be a mapping")
    required = {
        "entrypoint", "policy_class", "base_class", "runtime_revision",
        "policy_revision", "observation_keys", "observation_schema_sha256",
        "action_schema_sha256", "camera_policy_sha256", "service_endpoints_sha256",
        "reset_policy",
    }
    need(set(manifest) == required, "external_policy manifest fields drift")
    need(manifest["entrypoint"] == "policy.py", "external entrypoint must be policy.py")
    need(manifest["policy_class"] == "Policy" and manifest["base_class"] == "BasePolicy",
         "external policy must declare Policy(BasePolicy)")
    for field in ("runtime_revision", "policy_revision"):
        text(manifest[field], f"manifest.{field}")
    keys = manifest["observation_keys"]
    need(isinstance(keys, list) and keys and all(isinstance(x, str) and x.strip() for x in keys)
         and len(set(keys)) == len(keys),
         "invalid observation allowlist")
    for field in ("observation_schema_sha256", "action_schema_sha256",
                  "camera_policy_sha256", "service_endpoints_sha256"):
        sha256_text(manifest[field], f"manifest.{field}")
    need(manifest["reset_policy"] == "budget_monotone_same_seed_replay",
         "reset policy must not replenish budget")
    need(manifest["action_schema_sha256"] == action_spec.sha256,
         "manifest action schema digest mismatch")
    need(manifest["camera_policy_sha256"] == digest(dict(camera_spec)),
         "manifest camera policy digest mismatch")
    return {"observation_keys": tuple(keys), "manifest_sha256": digest(dict(manifest))}


def validate_camera(ledger: Mapping[str, Any], *, tick: int,
                    camera_spec: Mapping[str, Any],
                    seen_captures: set[str], seen_physical_reads: set[str]) -> dict[str, Any]:
    need(isinstance(ledger, Mapping), "camera ledger must be a mapping")
    required = {
        "tick", "physical_reads", "cache_hits", "read_requests", "capture_id",
        "physical_read_id", "frame_ids", "fresh_capture", "charged_to_control_clock",
    }
    need(set(ledger) == required, "camera ledger fields drift")
    need(type(ledger["tick"]) is int and ledger["tick"] == tick, "camera ledger tick mismatch")
    need(camera_spec.get("mode") == "one_capture_shared_packet",
         "only one_capture_shared_packet is admissible for the baseline cell")
    need(type(camera_spec.get("max_physical_reads_per_tick")) is int and
         camera_spec["max_physical_reads_per_tick"] == 1 and
         camera_spec.get("count_acquisition_in_control_clock") is True,
         "camera policy is not the pinned one-read clocked policy")
    reads = ledger["physical_reads"]
    hits = ledger["cache_hits"]
    requests = ledger["read_requests"]
    need(type(reads) is int and reads == 1, "exactly one fresh physical read is required")
    need(type(hits) is int and hits >= 0, "invalid cache hit count")
    need(type(requests) is int and requests >= 2 and reads + hits == requests,
         "camera requests are not fully accounted for")
    capture_id = text(ledger["capture_id"], "capture_id")
    physical_read_id = text(ledger["physical_read_id"], "physical_read_id")
    need(capture_id not in seen_captures, "capture_id reused across ticks")
    need(physical_read_id not in seen_physical_reads,
         "physical_read_id reused across ticks")
    frame_ids = ledger["frame_ids"]
    need(isinstance(frame_ids, list) and len(frame_ids) == requests and
         all(isinstance(f, str) and f.strip() and f == frame_ids[0] for f in frame_ids),
         "brain and cerebellum must observe one frame")
    need(ledger["fresh_capture"] is True and ledger["charged_to_control_clock"] is True,
         "camera read must be fresh and clocked")
    seen_captures.add(capture_id)
    seen_physical_reads.add(physical_read_id)
    return {
        "capture_id": capture_id, "physical_read_id": physical_read_id,
        "frame_id": frame_ids[0], "physical_reads": reads, "cache_hits": hits,
    }


def validate_observation(packet: Mapping[str, Any], *, instance_id: str, tick: int,
                         observation_schema_sha256: str, allowed_keys: Sequence[str],
                         camera_spec: Mapping[str, Any], seen_captures: set[str],
                         seen_physical_reads: set[str]) -> dict[str, Any]:
    need(isinstance(packet, Mapping), "observation packet must be a mapping")
    required = {"instance_id", "tick", "source_stamp", "snapshot_id",
                "observation_schema_sha256", "available_keys", "consumers", "camera"}
    need(set(packet) == required, "observation packet fields drift")
    need(packet["instance_id"] == instance_id and type(packet["tick"]) is int and packet["tick"] == tick,
         "observation instance/tick mismatch")
    for field in ("source_stamp", "snapshot_id", "observation_schema_sha256"):
        text(packet[field], f"observation.{field}")
    need(packet["observation_schema_sha256"] == observation_schema_sha256,
         "observation schema digest mismatch")
    available = packet["available_keys"]
    need(isinstance(available, list) and all(isinstance(x, str) for x in available)
         and len(available) == len(allowed_keys) and set(available) == set(allowed_keys),
         "baseline packet does not match the declared observation keys")
    consumers = packet["consumers"]
    need(isinstance(consumers, Mapping) and set(consumers) == {"brain", "cerebellum"},
         "brain and cerebellum must share one observation packet")
    for role, receipt in consumers.items():
        need(isinstance(receipt, Mapping), f"invalid {role} observation receipt")
        need(set(receipt) == {"instance_id", "tick", "snapshot_id", "source_stamp"},
             f"{role} observation receipt fields drift")
        need(receipt["instance_id"] == instance_id and type(receipt["tick"]) is int and receipt["tick"] == tick and
             receipt["snapshot_id"] == packet["snapshot_id"] and
             receipt["source_stamp"] == packet["source_stamp"],
             f"{role} received a different observation")
    camera = validate_camera(packet["camera"], tick=tick, camera_spec=camera_spec,
                             seen_captures=seen_captures,
                             seen_physical_reads=seen_physical_reads)
    return {"snapshot_id": packet["snapshot_id"], "camera": camera}


def validate_clock(clock: Mapping[str, Any]) -> dict[str, float]:
    need(isinstance(clock, Mapping), "clock must be a mapping")
    required = {"acquisition_ms", "brain_ms", "cerebellum_ms", "dispatch_ms",
                "control_ms", "clock_basis"}
    need(set(clock) == required, "clock fields drift")
    values = {name: finite_nonnegative(clock[name], f"clock.{name}")
              for name in CLOCK_COMPONENTS}
    control = finite_nonnegative(clock["control_ms"], "clock.control_ms")
    need(clock["clock_basis"] == "acquisition+brain+cerebellum+dispatch",
         "clock basis drift")
    need(control + 1e-9 >= sum(values.values()),
         "control clock undercounts acquisition/brain/cerebellum/dispatch")
    return {**values, "control_ms": control}


def validate_task(task: Mapping[str, Any]) -> str:
    need(isinstance(task, Mapping), "task must be a mapping")
    required = {"suite", "task_id", "seed_index", "init_state_id"}
    need(set(task) == required, "task binding fields drift")
    text(task["suite"], "task.suite")
    for name in ("task_id", "seed_index", "init_state_id"):
        need(type(task[name]) is int and task[name] >= 0, f"invalid task.{name}")
    need(not (task["suite"] == "libero_object" and task["task_id"] in SEALED_OBJECT_TASKS),
         "libero_object tasks 7--9 are permanently sealed")
    return digest(dict(task))


def validate_lifecycle(events: Sequence[Mapping[str, Any]], *, mode: str,
                       max_attempts: int, wall_budget_ms: int) -> dict[str, Any]:
    need(mode in MODES, "invalid lifecycle mode")
    need(isinstance(events, Sequence) and not isinstance(events, (str, bytes)) and events,
         "lifecycle must be a non-empty sequence")
    remaining = float(wall_budget_ms)
    debit = []
    attempts = 0
    terminal = None
    last_operation = None
    for index, event in enumerate(events):
        need(isinstance(event, Mapping), f"lifecycle[{index}] must be a mapping")
        required = {"operation", "remaining_budget_before", "remaining_budget_after"}
        need(set(event).issubset(required | {"same_seed"}),
             f"lifecycle[{index}] fields drift")
        operation = event.get("operation")
        need(operation in LIFECYCLE_OPERATIONS, f"unknown lifecycle operation: {operation}")
        before = finite_nonnegative(event.get("remaining_budget_before"),
                                   f"lifecycle[{index}].remaining_budget_before")
        after = finite_nonnegative(event.get("remaining_budget_after"),
                                  f"lifecycle[{index}].remaining_budget_after")
        need(before <= remaining + 1e-9,
             f"lifecycle[{index}] budget exceeds run budget")
        need(after <= before + 1e-9,
             f"lifecycle[{index}] replenishes the budget")
        debit.append(before - after)
        remaining = after
        last_operation = operation
        if operation in {"append", "revise", "repeat"}:
            attempts += 1
            need(attempts <= max_attempts, "lifecycle attempt budget exceeded")
        if operation in {"revise", "repeat"}:
            need(attempts > 1, "a revision or repeat requires a prior program")
            need(mode == "playground", "Exam cannot revise or repeat a program")
            need(event.get("same_seed") is True,
                 "Playground revise/repeat must declare same_seed")
        else:
            need("same_seed" not in event,
                 "same_seed is only valid for Playground revise/repeat")
        if operation in TERMINAL_OPERATIONS:
            need(index == len(events) - 1, "lifecycle continues after terminal operation")
            terminal = operation
    need(terminal is not None, "lifecycle must end with done/give_up/terminal failure")
    return {"attempts": attempts, "remaining_budget_ms": remaining,
            "operation_debit_ms": math.fsum(debit),
            "terminal_operation": terminal, "last_operation": last_operation}


def _validate_handoff(handoff: Any, *, direction: str, token: str | None = None) -> str:
    need(isinstance(handoff, Mapping), "handoff must be a mapping")
    need(set(handoff) == {"direction", "token", "expected_return"},
         "handoff fields drift")
    need(handoff["direction"] == direction, f"handoff direction must be {direction}")
    current = text(handoff["token"], "handoff.token")
    need(isinstance(handoff["expected_return"], bool),
         "handoff.expected_return must be bool")
    if token is not None:
        need(current == token, "handoff token mismatch")
    return current


def validate_trace(trace: Mapping[str, Any]) -> dict[str, Any]:
    """Validate a score-free Direct or Open-RUA Hybrid execution trace."""
    need(isinstance(trace, Mapping), "trace must be a mapping")
    required = {"protocol", "instance_id", "mode", "task", "action_spec",
                "camera_spec", "external_policy", "compatibility", "wall_budget_ms",
                "max_ticks", "max_attempts", "rate_hz", "lifecycle", "ticks"}
    need(set(trace) == required, "trace fields drift")
    need(trace["protocol"] == PROTOCOL, "protocol drift")
    instance_id = text(trace["instance_id"], "instance_id")
    mode = trace["mode"]
    need(mode in MODES, "invalid mode")
    wall_budget_ms = trace["wall_budget_ms"]
    max_ticks = trace["max_ticks"]
    max_attempts = trace["max_attempts"]
    rate_hz = trace["rate_hz"]
    need(type(wall_budget_ms) is int and wall_budget_ms > 0, "invalid wall budget")
    need(type(max_ticks) is int and max_ticks > 0, "invalid max_ticks")
    need(type(max_attempts) is int and max_attempts > 0, "invalid max_attempts")
    need(type(rate_hz) is int and rate_hz > 0, "invalid rate_hz")
    task_digest = validate_task(trace["task"])
    action_spec = ActionSpec.from_mapping(trace["action_spec"])
    camera_spec = trace["camera_spec"]
    need(isinstance(camera_spec, Mapping), "camera_spec must be a mapping")
    need(set(camera_spec) == {"mode", "max_physical_reads_per_tick",
                             "count_acquisition_in_control_clock"},
         "camera_spec fields drift")
    manifest_info = validate_action_spec_and_manifest(trace["external_policy"],
                                                      action_spec, camera_spec)
    compatibility = trace["compatibility"]
    need(isinstance(compatibility, Mapping) and set(compatibility) == {"status", "reasons"},
         "compatibility fields drift")
    compatibility_status = compatibility["status"]
    need(compatibility_status in COMPATIBILITY, "invalid compatibility status")
    need(isinstance(compatibility["reasons"], list) and
         all(isinstance(x, str) and x for x in compatibility["reasons"]),
         "invalid compatibility reasons")
    lifecycle = validate_lifecycle(trace["lifecycle"], mode=mode,
                                   max_attempts=max_attempts,
                                   wall_budget_ms=wall_budget_ms)
    ticks = trace["ticks"]
    need(isinstance(ticks, Sequence) and not isinstance(ticks, (str, bytes)),
         "ticks must be a sequence")
    if compatibility_status != "pass":
        need(not ticks and compatibility["reasons"] and not lifecycle["attempts"] and
             lifecycle["terminal_operation"] == "give_up",
             "NC/error must give a reason and give up without execution")
        return {
            "status": compatibility_status, "score_eligible": False,
            "unknown_execution": False, "ticks": 0, "delegated_ticks": 0,
            "handoffs": 0, "handbacks": 0, "camera_reads": 0,
            "task_sha256": task_digest, **manifest_info, "lifecycle": lifecycle,
            "score_boundary": {"physical_trials": 0, "model_scores": 0,
                               "official_score_claimed": False},
        }

    seen_captures: set[str] = set()
    seen_physical_reads: set[str] = set()
    seen_source_stamps: set[str] = set()
    need(not compatibility["reasons"], "compatible trace cannot have exclusion reasons")
    seen_requests: set[str] = set()
    seen_snapshots, seen_frames, seen_grants = set(), set(), set()
    camera_requests = cache_hits = 0
    costs = []
    active_token: str | None = None
    expected_return = False
    delegated_ticks = 0
    handoffs = 0
    handbacks = 0
    unknown = False
    rejected = False
    previous_tick = -1
    for index, tick_record in enumerate(ticks):
        need(isinstance(tick_record, Mapping), f"ticks[{index}] must be a mapping")
        required_tick = {"tick", "request_id", "source_stamp", "control_path", "owner",
                         "observation", "clock", "action", "handoff", "execution_status"}
        need(set(tick_record) == required_tick, f"ticks[{index}] fields drift")
        tick = tick_record["tick"]
        need(type(tick) is int and tick == previous_tick + 1,
             "tick indices must be contiguous")
        previous_tick = tick
        need(tick < max_ticks, "control tick budget exceeded")
        request_id = text(tick_record["request_id"], f"ticks[{index}].request_id")
        need(request_id not in seen_requests, "request_id reused")
        seen_requests.add(request_id)
        source_stamp = text(tick_record["source_stamp"], f"ticks[{index}].source_stamp")
        need(source_stamp not in seen_source_stamps, "source_stamp reused")
        seen_source_stamps.add(source_stamp)
        observation = tick_record["observation"]
        observation_summary = validate_observation(
            observation, instance_id=instance_id, tick=tick,
            observation_schema_sha256=trace["external_policy"]["observation_schema_sha256"],
            allowed_keys=manifest_info["observation_keys"], camera_spec=camera_spec,
            seen_captures=seen_captures, seen_physical_reads=seen_physical_reads,
        )
        need(observation["source_stamp"] == source_stamp,
             "tick source_stamp differs from observation")
        snapshot = observation_summary["snapshot_id"]
        frame = observation_summary["camera"]["frame_id"]
        need(snapshot not in seen_snapshots and frame not in seen_frames,
             "snapshot or frame identity reused across ticks")
        seen_snapshots.add(snapshot)
        seen_frames.add(frame)
        camera_requests += observation["camera"]["read_requests"]
        cache_hits += observation_summary["camera"]["cache_hits"]
        costs.append(validate_clock(tick_record["clock"])["control_ms"])
        status = tick_record["execution_status"]
        need(status in EXECUTION, "invalid tick execution_status")
        path = tick_record["control_path"]
        owner = tick_record["owner"]
        need(path in {"direct", "delegated"}, "invalid control_path")
        need(owner in {"brain", "cerebellum"}, "invalid owner")
        handoff = tick_record["handoff"]
        if active_token is None:
            if path == "direct":
                need(owner == "brain" and handoff is None,
                     "direct control must belong to brain without a handoff")
            else:
                need(owner == "cerebellum",
                     "delegated control must belong to cerebellum")
                active_token = _validate_handoff(handoff, direction="brain_to_cerebellum")
                need(active_token not in seen_grants, "delegation token reused")
                seen_grants.add(active_token)
                expected_return = bool(handoff["expected_return"])
                handoffs += 1
        else:
            if path == "delegated":
                need(owner == "cerebellum" and handoff is None,
                     "active delegation continues under cerebellum without a hand-back")
            else:
                need(owner == "brain", "direct path must be brain-owned")
                _validate_handoff(handoff, direction="cerebellum_to_brain",
                                  token=active_token)
                need(handoff["expected_return"] is expected_return,
                     "hand-back expected_return flag drift")
                active_token = None
                expected_return = False
                handbacks += 1
        if path == "delegated" and active_token is not None:
            delegated_ticks += 1
        validate_action(tick_record["action"], action_spec)
        if status in {"unknown_execution", "rejected"}:
            unknown = unknown or status == "unknown_execution"
            rejected = rejected or status == "rejected"
            need(index == len(ticks) - 1,
                 "execution cannot continue after unknown/rejected status")
    need(len(ticks) > 0 or compatibility_status != "pass",
         "compatible trace must contain at least one tick")
    terminal = lifecycle["terminal_operation"]
    need(unknown == (terminal == "unknown_execution") and rejected == (terminal == "rejected"),
         "terminal status contradicts the last dispatch")
    need(lifecycle["attempts"] or (len(ticks) == 1 and (unknown or rejected)),
         "executed commands require a program")
    # Unassigned gaps between lifecycle events cannot cover uncharged tick costs.
    control_ms = math.fsum(costs)
    need(control_ms <= lifecycle["operation_debit_ms"] + 1e-9,
         "control exceeds explicit lifecycle debit")
    if active_token is not None and not (unknown or rejected):
        need(not expected_return and terminal == "give_up",
             "delegation without return cannot close as a successful episode")
    return {
        "status": "pass", "score_eligible": False, "unknown_execution": unknown,
        "rejected_execution": rejected,
        "ticks": len(ticks), "delegated_ticks": delegated_ticks,
        "handoffs": handoffs, "handbacks": handbacks,
        "camera_reads": len(seen_physical_reads), "task_sha256": task_digest,
        "camera_requests": camera_requests, "camera_hits": cache_hits, "control_ms": control_ms,
        "outstanding_expected_return": active_token is not None and expected_return,
        **manifest_info, "lifecycle": lifecycle,
        "score_boundary": {"physical_trials": 0, "model_scores": 0,
                           "official_score_claimed": False},
        "observation_last_snapshot_id": ticks[-1]["observation"]["snapshot_id"],
    }


def compare_direct_hybrid(direct: Mapping[str, Any], hybrid: Mapping[str, Any]) -> dict[str, Any]:
    """Check that Direct and Hybrid are a matched benchmark cell."""
    fields = (
        "task_key", "seed_index", "init_state_id", "observation_schema_sha256",
        "action_schema_sha256", "camera_policy_sha256", "runtime_revision",
        "policy_revision", "service_endpoints_sha256", "wall_budget_ms",
        "max_ticks", "rate_hz", "initial_state_sha256",
    )
    need(isinstance(direct, Mapping) and isinstance(hybrid, Mapping), "pair must contain two cells")
    reasons = []
    for field in fields:
        if field not in direct or field not in hybrid:
            reasons.append(f"{field}_missing")
            continue
        values = direct[field], hybrid[field]
        if field in ("seed_index", "init_state_id", "wall_budget_ms", "max_ticks", "rate_hz"):
            minimum = 0 if field in ("seed_index", "init_state_id") else 1
            valid = all(type(v) is int and v >= minimum for v in values)
        elif field.endswith("_sha256"):
            valid = all(isinstance(v, str) and len(v) == 64 and not set(v) - HEX for v in values)
        else:
            valid = all(isinstance(v, str) and v.strip() and "\x00" not in v for v in values)
        if not valid:
            reasons.append(f"{field}_invalid")
        elif values[0] != values[1]:
            reasons.append(f"{field}_mismatch")
    if (set(direct) | set(hybrid)) - {*fields, "control_path"}:
        reasons.append("unregistered_cell_fields")
    if direct.get("control_path") != "direct":
        reasons.append("left_cell_not_direct")
    if hybrid.get("control_path") != "hybrid":
        reasons.append("right_cell_not_hybrid")
    return {"comparable": not reasons, "reasons": reasons,
            "score_boundary": {"physical_trials": 0, "model_scores": 0}}


def score_free_receipt(summary: Mapping[str, Any]) -> dict[str, Any]:
    """Normalize a conformance result without manufacturing a task score."""
    return {
        "protocol": PROTOCOL, "status": summary.get("status"),
        "score_eligible": False,
        "unknown_execution": bool(summary.get("unknown_execution", False)),
        "rejected_execution": bool(summary.get("rejected_execution", False)),
        "physical_trials": 0, "model_scores": 0,
        "official_score_claimed": False,
        "reason": "interface conformance only; independent physical check and replay required",
    }


def load_json(path: Path) -> dict[str, Any]:
    need(path.is_file(), f"missing trace: {path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    need(isinstance(value, dict), "trace JSON must be an object")
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    args = parser.parse_args(argv)
    summary = validate_trace(load_json(args.trace))
    print(json.dumps({"summary": summary, "receipt": score_free_receipt(summary)},
                     ensure_ascii=False, sort_keys=True))
    return 0


__all__ = [
    "ActionSpec", "ConformanceError", "PROTOCOL", "compare_direct_hybrid",
    "digest", "score_free_receipt", "validate_action", "validate_trace",
]


if __name__ == "__main__":
    raise SystemExit(main())
