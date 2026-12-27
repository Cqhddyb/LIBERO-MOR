"""Live host core for a RoboRSIBench-ASPIRE worker on a VLA-Diag task.

The module deliberately stops one layer below the third-party socket runtime:
it provides the host-owned API semantics and a deterministic in-process seam
that a real Policy(BasePolicy) IPC server can call.  It does not run a policy,
start third-party services, or score an episode.  The existing ASPIRE manifest
and trace validators remain the source of truth for the public event shape.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import sys
import time
from typing import Any, Callable, Mapping, Sequence

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for relative in ("codex-033-rua-aspire", "codex-036-rua-aspire-interop"):
    path = ROOT / relative
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import aspire_external as external  # noqa: E402


PROTOCOL = "vla-diag-rua-aspire-live-host-v1"
ADAPTER_REVISION = "c044002"
PHASES = ("playground", "exam")
SEALED_SUITE = "libero_object"
SEALED_TASK_IDS = frozenset({7, 8, 9})

SCORE_BOUNDARY = {
    "official_aspire_score_claimed": False,
    "native_vla_leaderboard": False,
    "physical_trials": 0,
    "model_scores": 0,
}


class HostError(ValueError):
    """A fail-closed host API or lifecycle violation."""


def encode(value: Any) -> bytes:
    return json.dumps(value, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode()


def digest(value: Any) -> str:
    raw = value if isinstance(value, bytes) else encode(value)
    return sha256(raw).hexdigest()


def need(condition: bool, message: str) -> None:
    if not condition:
        raise HostError(message)


def _positive_int(value: Any, name: str) -> int:
    need(type(value) is int and not isinstance(value, bool) and value >= 0,
         f"invalid {name}")
    return value


def _task(task: Mapping[str, Any]) -> dict[str, Any]:
    fields = {"suite", "task_id", "seed_index", "init_state_id",
              "sealed_holdout_touched"}
    need(type(task) is dict and set(task) == fields, "invalid task binding")
    need(type(task["suite"]) is str and task["suite"], "invalid task suite")
    for key in ("task_id", "seed_index", "init_state_id"):
        _positive_int(task[key], key)
    need(type(task["sealed_holdout_touched"]) is bool,
         "invalid sealed-holdout flag")
    if task["suite"] == SEALED_SUITE and task["task_id"] in SEALED_TASK_IDS:
        raise HostError("libero_object tasks 7--9 are permanently sealed")
    need(task["sealed_holdout_touched"] is False,
         "sealed holdout must remain untouched")
    return dict(task)


def _snapshot_id(value: Any) -> Any:
    """Hash complete sensor bytes plus format, never a truncated ndarray repr."""
    if isinstance(value, bytes):
        return {"bytes_sha256": digest(value), "size": len(value)}
    if hasattr(value, "dtype") and hasattr(value, "tobytes"):
        import numpy as np
        need(isinstance(value, np.ndarray) and value.dtype.kind in "buif" and np.isfinite(value).all(),
             "expected a finite numeric sensor array")
        return {"array_sha256": digest(value.tobytes(order="C")),
                "dtype": value.dtype.str, "shape": list(value.shape)}
    if isinstance(value, Mapping):
        return {k: _snapshot_id(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_snapshot_id(v) for v in value]
    return value


def _reference(prefix: str, value: Any) -> str:
    return f"{prefix}-{digest(value)[:16]}"


@dataclass(frozen=True)
class HostConfig:
    """Immutable host metadata for one policy node or Exam seed."""

    phase: str
    seed: int
    task: dict[str, Any]
    available_keys: tuple[str, ...]
    step_budget: int
    manifest_sha256: str

    def __post_init__(self) -> None:
        need(self.phase in PHASES, "invalid phase")
        _positive_int(self.seed, "seed")
        _positive_int(self.step_budget, "step budget")
        _task(self.task)
        keys = list(self.available_keys)
        external._list_of_strings(keys, "available keys")
        need(set(keys) <= set(external.OBSERVATION_KEYS),
             "available key is outside the host namespace")
        need(type(self.manifest_sha256) is str and
             external.HEX64.fullmatch(self.manifest_sha256) is not None,
             "invalid manifest digest")


class LiveHost:
    """Host-owned ASPIRE API semantics with a deterministic executor seam.

    ``observation_provider`` receives ``(frame, keys)`` and returns a mapping
    containing exactly those delivered keys.  ``action_executor`` receives
    ``(payload, admitted_steps)`` and returns either an integer executed-step
    count or ``{"executed_steps": int, "simulation_steps": int}``.
    Neither callback is trusted with scoring, hidden labels, or denominator
    decisions; those remain outside this module.
    """

    def __init__(
        self,
        config: HostConfig,
        *,
        observation_provider: Callable[[int, tuple[str, ...]], Mapping[str, Any]],
        action_executor: Callable[[Mapping[str, Any], int], Any],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.config = config
        self._observation_provider = observation_provider
        self._action_executor = action_executor
        self._clock = clock
        self._started = clock()
        self._last = self._started
        self._frame = 0
        self._capture = None
        self._action_ref = None
        self._used_steps = 0
        self._simulation_steps = 0
        self._inference_wait_ms = 0.0
        self._events: list[dict[str, Any]] = []
        self._request_receipts: dict[str, dict[str, Any]] = {}
        self._request_index = 0
        self._declaration: str | None = None
        self._declaration_source: str | None = None
        self._model_usage = {"by_source": {"gateway": [], "policy": []}}

    @property
    def frame(self) -> int:
        return self._frame

    @property
    def events(self) -> tuple[dict[str, Any], ...]:
        return tuple(self._events)

    @property
    def remaining_steps(self) -> int:
        return self.config.step_budget - self._used_steps

    def _tick(self, *, simulation_steps: int = 0) -> None:
        self._frame += 1
        self._capture = None
        self._action_ref = None
        self._simulation_steps += _positive_int(simulation_steps, "simulation steps")
        self._last = self._clock()

    def _record(self, event: dict[str, Any]) -> dict[str, Any]:
        # Validate before retaining the event so a malformed host response can
        # never be mistaken for a valid trace later.
        external.validate_event(event, phase=self.config.phase,
                                available_keys=list(self.config.available_keys))
        self._events.append(dict(event))
        return dict(event)

    def read(self, requested_keys: Sequence[str], *, ref: str | None = None) -> dict[str, Any]:
        requested = list(requested_keys)
        auth = external.authorize_read(requested, list(self.config.available_keys))
        event = {
            "op": "read",
            "frame": self._frame,
            "requested_keys": requested,
            "delivered_keys": auth["delivered_keys"],
            "denied_keys": auth["denied_keys"],
            "observation_ref": None,
        }
        if not auth["ok"]:
            self._record(event)
            raise HostError(f"unauthorized read: {auth['denied_keys']}")
        if ref is not None:
            need(isinstance(ref, str) and bool(ref), "invalid frame reference")
            if self._capture is not None and ref == self._capture[0]:
                snapshot = self._capture[1]
                need(set(requested) <= set(snapshot), "requested keys were not in captured frame")
                event["observation_ref"] = ref
                self._record(event)
                return {key: deepcopy(snapshot[key]) for key in requested}
            need(ref == self._action_ref, "expired or unknown observation reference")
        values = self._observation_provider(
            self._frame, tuple(auth["delivered_keys"]),
        )
        need(isinstance(values, Mapping), "observation provider must return a mapping")
        need(set(values) == set(auth["delivered_keys"]),
             "observation provider returned an unexpected key set")
        event["observation_ref"] = ref or _reference(
            "obs", {"frame": self._frame, "keys": auth["delivered_keys"],
                    "values": _snapshot_id(values)},
        )
        self._capture = (event["observation_ref"], deepcopy(dict(values)))
        self._action_ref = None
        self._record(event)
        return dict(values)

    def _new_request_id(self) -> str:
        self._request_index += 1
        return f"action-{self._request_index:04d}"

    def action(self, payload: Mapping[str, Any], *, steps: int = 1,
               capture_ref: bool = True) -> dict[str, Any]:
        need(isinstance(payload, Mapping), "action payload must be a mapping")
        requested = _positive_int(steps, "requested steps")
        before = self.remaining_steps
        admitted = min(requested, before)
        request_id = self._new_request_id()
        executed = 0
        sim_steps = 0
        if admitted:
            result = self._action_executor(payload, admitted)
            if isinstance(result, Mapping):
                executed = _positive_int(result.get("executed_steps"),
                                         "executed steps")
                sim_steps = _positive_int(result.get("simulation_steps", executed),
                                         "simulation steps")
            else:
                executed = _positive_int(result, "executed steps")
                sim_steps = executed
            need(executed <= admitted, "executor exceeded admitted steps")
        self._used_steps += executed
        self._tick(simulation_steps=sim_steps)
        after = self.remaining_steps
        status = ("not_executed" if executed == 0 else
                  "executed" if admitted == requested and executed == admitted
                  else "partially_executed")
        observation_ref = (_reference(
            "obs", {"frame": self._frame, "request_id": request_id},
        ) if executed and capture_ref else None)
        self._action_ref = observation_ref
        event = {
            "op": "action",
            "frame": self._frame,
            "requested_steps": requested,
            "admitted_steps": admitted,
            "executed_steps": executed,
            "charged_steps": executed,
            "budget_before": before,
            "budget_after": after,
            "status": status,
            "observation_ref": observation_ref,
        }
        self._record(event)
        receipt = {
            "request_id": request_id,
            "execution_state": status,
            "requested_steps": requested,
            "admitted_steps": admitted,
            "executed_steps": executed,
            "start_frame": self._frame - (1 if executed else 0),
            "end_frame": self._frame if executed else None,
            "observation_ref": observation_ref,
        }
        self._request_receipts[request_id] = receipt
        return dict(receipt)

    def request_status(self, request_id: str) -> dict[str, Any]:
        need(type(request_id) is str and request_id, "invalid request id")
        receipt = self._request_receipts.get(request_id)
        if receipt is None:
            event = {
                "op": "request.status", "frame": self._frame,
                "request_id": request_id, "status": "unknown",
                "execution_state": "unknown", "executed_steps": None,
            }
            self._record(event)
            return dict(event)
        event = {
            "op": "request.status", "frame": self._frame,
            "request_id": request_id, "status": "completed",
            "execution_state": receipt["execution_state"],
            "executed_steps": receipt["executed_steps"],
        }
        self._record(event)
        return dict(event)

    def plan(self, op: str, *, planner: str = "vla-diag-host") -> dict[str, Any]:
        need(op in ("plan_ee", "plan_motion"), "invalid planner operation")
        self._tick()
        event = {
            "op": op, "frame": self._frame, "planner": planner,
            "status": "planned", "observation_ref": _reference(
                "plan", {"frame": self._frame, "op": op, "planner": planner},
            ),
        }
        self._record(event)
        return dict(event)

    def snapshot(self, op: str) -> dict[str, Any]:
        need(op in ("navigation.map", "robot.get_state"),
             "invalid snapshot operation")
        self._tick()
        event = {
            "op": op, "frame": self._frame, "status": "returned",
            "observation_ref": _reference("snapshot", {
                "frame": self._frame, "op": op,
            }),
        }
        self._record(event)
        return dict(event)

    def record_policy_evidence(self, kind: str, *, status: str = "recorded") -> None:
        need(kind in ("program", "verification"), "invalid policy evidence kind")
        need(status in ("recorded", "failed"), "invalid policy evidence status")
        self._record({"op": "policy.record", "frame": self._frame,
                      "kind": kind, "status": status})

    def record_model_usage(self, row: Mapping[str, Any]) -> None:
        need(isinstance(row, Mapping), "model usage row must be a mapping")
        source = row.get("source")
        need(source in ("gateway", "policy"), "invalid model usage source")
        candidate = {
            "by_source": {
                key: list(rows)
                for key, rows in self._model_usage["by_source"].items()
            }
        }
        candidate["by_source"][source].append(dict(row))
        # Validate before committing so a malformed or duplicate call cannot
        # poison the remainder of the session.
        external.validate_model_usage(candidate)
        self._model_usage = candidate

    def add_inference_wait(self, milliseconds: float) -> None:
        need(isinstance(milliseconds, (int, float)) and
             not isinstance(milliseconds, bool) and milliseconds >= 0,
             "invalid inference wait")
        self._inference_wait_ms += float(milliseconds)

    def _declare(self, op: str, *, reason: str | None = None,
                 include_settled_attempt: bool = False,
                 declaration_source: str = "agent") -> dict[str, Any]:
        need(op in ("done", "give_up"), "invalid declaration")
        need(self._declaration is None, "duplicate declaration")
        need(declaration_source in ("agent", "adapter"),
             "invalid declaration source")
        event: dict[str, Any] = {"op": op,
                                 "declaration_source": declaration_source}
        if reason is not None:
            event["reason"] = reason
        if include_settled_attempt:
            event["include_settled_attempt"] = True
        self._record(event)
        self._declaration = op
        self._declaration_source = declaration_source
        return {"submitted": True, "declaration": op}

    def done(self, *, reason: str | None = None,
             include_settled_attempt: bool = False,
             declaration_source: str = "agent") -> dict[str, Any]:
        return self._declare("done", reason=reason,
                             include_settled_attempt=include_settled_attempt,
                             declaration_source=declaration_source)

    def give_up(self, *, reason: str | None = None,
                include_settled_attempt: bool = False,
                declaration_source: str = "agent") -> dict[str, Any]:
        return self._declare("give_up", reason=reason,
                             include_settled_attempt=include_settled_attempt,
                             declaration_source=declaration_source)

    def reset(self) -> None:
        need(self.config.phase == "playground", "reset is Exam-forbidden")
        need(self._declaration is None, "cannot reset after declaration")
        self._record({"op": "reset"})
        self._frame = 0
        self._capture = None
        self._action_ref = None
        # Playground retries share a single practice budget. Do not refund
        # executed actions or erase elapsed simulation time on scene reset.

    def finish(self, *, status: str | None = None,
               declaration_source: str | None = None) -> None:
        need(self.config.phase == "playground", "finish is Exam-forbidden")
        event: dict[str, Any] = {"op": "finish"}
        if status is not None:
            event["status"] = status
        if declaration_source is not None:
            event["declaration_source"] = declaration_source
        self._record(event)

    def build_trace(self, *, independent_check_passed: bool,
                    wall_ms: float | None = None) -> dict[str, Any]:
        need(self._declaration is not None, "a final declaration is required")
        check = bool(independent_check_passed)
        if wall_ms is None:
            wall_ms = max(0.0, (self._clock() - self._started) * 1000.0)
        need(isinstance(wall_ms, (int, float)) and wall_ms >= 0,
             "invalid wall time")
        trace = {
            "protocol": external.PROTOCOL,
            "manifest_sha256": self.config.manifest_sha256,
            "phase": self.config.phase,
            "seed": self.config.seed,
            "available_keys": list(self.config.available_keys),
            "events": list(self._events),
            "declaration": self._declaration,
            "independent_check": {"passed": check},
            "autonomous_success": (
                self._declaration == "done" and check and
                self._declaration_source == "agent"
            ),
            "model_usage": self._model_usage,
            "timing": {
                "wall_ms": float(wall_ms),
                "simulation_steps": self._simulation_steps,
                "inference_wait_ms": float(self._inference_wait_ms),
            },
            "physical_trials": 0,
            "model_scores": 0,
            "official_score_claimed": False,
        }
        return trace

    def build_receipt(self, *, independent_check_passed: bool,
                      task: Mapping[str, Any] | None = None,
                      wall_ms: float | None = None) -> dict[str, Any]:
        trace = self.build_trace(independent_check_passed=independent_check_passed,
                                 wall_ms=wall_ms)
        # Validate against the exact public normalized event schema before
        # returning a receipt to a future socket adapter.
        return {
            "protocol": PROTOCOL,
            "manifest_sha256": self.config.manifest_sha256,
            "task": _task(task if task is not None else self.config.task),
            "trace": trace,
            "trace_sha256": digest(trace),
            "request_receipts": list(self._request_receipts.values()),
            "score_boundary": dict(SCORE_BOUNDARY),
        }


def build_live_host_receipt(*, policy_root: Path, task: Mapping[str, Any],
                            phase: str, seed: int,
                            available_keys: Sequence[str],
                            step_budget: int,
                            observation_provider: Callable[[int, tuple[str, ...]], Mapping[str, Any]],
                            action_executor: Callable[[Mapping[str, Any], int], Any],
                            worker: Callable[[LiveHost], None],
                            independent_check_passed: bool,
                            policy_id: str = "aspire-policy",
                            wall_ms: float | None = 0.0) -> dict[str, Any]:
    """Run a deterministic in-process worker through the live host seam.

    This is the code-gate/smoke entry point.  It uses the same manifest and
    normalized trace that a future real IPC server will persist.  It is not a
    physical trial and always retains the zero-score boundary.
    """
    task_value = _task(dict(task))
    manifest = external.build_manifest(
        Path(policy_root), adapter_revision=ADAPTER_REVISION,
        requested_keys=list(available_keys), available_keys=list(available_keys),
        policy_id=policy_id,
    )
    external.validate_manifest(manifest)
    config = HostConfig(
        phase=phase, seed=seed, task=task_value,
        available_keys=tuple(available_keys), step_budget=step_budget,
        manifest_sha256=manifest["manifest_sha256"],
    )
    host = LiveHost(config, observation_provider=observation_provider,
                    action_executor=action_executor)
    worker(host)
    trace = host.build_trace(independent_check_passed=independent_check_passed,
                             wall_ms=wall_ms)
    external.validate_trace(trace, manifest=manifest)
    receipt = host.build_receipt(independent_check_passed=independent_check_passed,
                                 task=task_value, wall_ms=wall_ms)
    receipt["manifest"] = manifest
    receipt["trace_sha256"] = digest(trace)
    receipt["receipt_sha256"] = digest({k: v for k, v in receipt.items()
                                        if k != "receipt_sha256"})
    return receipt


def contract() -> dict[str, Any]:
    return {
        "protocol": PROTOCOL,
        "adapter_revision": ADAPTER_REVISION,
        "official_policy_entrypoint": "policy.py",
        "official_policy_base_class": "Policy(BasePolicy)",
        "host_api": [
            "read", "plan_ee", "plan_motion", "action", "request.status",
            "navigation.map", "robot.get_state", "robot.move_joints",
            "policy.record", "done", "give_up", "reset", "finish",
        ],
        "score_boundary": dict(SCORE_BOUNDARY),
        "physical_admission": [
            "real_worker_ipc",
            "manual_service_health",
            "independent_host_check",
            "strict_strict20_relaxed_weak",
            "cpu_or_no_render_replay",
        ],
        "sealed_tasks": {"suite": SEALED_SUITE, "task_ids": sorted(SEALED_TASK_IDS)},
    }


def validate_receipt(receipt: Mapping[str, Any]) -> bool:
    need(isinstance(receipt, Mapping), "receipt must be a mapping")
    required = {"protocol", "manifest_sha256", "task", "trace",
                "trace_sha256", "request_receipts", "score_boundary",
                "manifest", "receipt_sha256"}
    need(set(receipt) == required, "receipt fields drift")
    body = {k: receipt[k] for k in receipt if k != "receipt_sha256"}
    need(receipt["receipt_sha256"] == digest(body), "receipt digest drift")
    need(receipt["protocol"] == PROTOCOL, "receipt protocol drift")
    manifest = receipt["manifest"]
    external.validate_manifest(manifest)
    need(receipt["manifest_sha256"] == manifest["manifest_sha256"],
         "manifest digest mismatch")
    external.validate_trace(receipt["trace"], manifest=manifest)
    need(receipt["trace_sha256"] == digest(receipt["trace"]),
         "trace digest drift")
    _task(receipt["task"])
    need(receipt["score_boundary"] == SCORE_BOUNDARY,
         "score boundary drift")
    need(type(receipt["request_receipts"]) is list,
         "request receipts must be a list")
    return True


if __name__ == "__main__":
    print(json.dumps(contract(), indent=2, sort_keys=True))
