"""Small host-side adapter for an Open-RUA Hybrid worker pair.

The adapter is intentionally a deterministic seam: it does not load a model,
launch a simulator, or decide physical success. It captures once, calls both
actors with the same packet, chooses the declared writer at block boundaries,
dispatches one continuous action, and emits the tick receipt validated by
``open_hybrid_profile``.
"""
from __future__ import annotations

from copy import deepcopy
import time
from typing import Any, Callable, Mapping, Sequence

from open_hybrid_profile import (ContractError, HybridProfile, digest,
                                 normalize_action, validate_tick)

Capture = Callable[[int], Mapping[str, Any]]
Actor = Callable[[Mapping[str, Any]], Sequence[Any]]
Selector = Callable[[int, Mapping[str, Any], Mapping[str, Sequence[float]]], str]
Dispatch = Callable[[Sequence[float]], Any]


class UnknownExecution(RuntimeError):
    """The dispatch boundary did not provide a trustworthy execution receipt."""


class OpenRUAHybridAdapter:
    """Run one score-free, matched-control tick for a declared profile."""

    def __init__(self, profile: HybridProfile, *, capture: Capture,
                 brain: Actor, cerebellum: Actor, dispatch: Dispatch,
                 selector: Selector | None = None,
                 clock: Callable[[], float] | None = None) -> None:
        self.profile = profile
        self.capture = capture
        self.brain = brain
        self.cerebellum = cerebellum
        self.dispatch = dispatch
        self.selector = selector
        self.clock = clock or time.perf_counter
        self._writer: str | None = None
        self.trace: list[dict[str, Any]] = []

    def _select_writer(self, tick: int, observation: Mapping[str, Any],
                       proposals: Mapping[str, Sequence[float]]) -> str:
        if self.profile.track == "direct":
            return "brain"
        if self.profile.track == "delegated":
            return "cerebellum"
        if tick % self.profile.block_ticks == 0:
            writer = self.selector(tick, observation, proposals) if self.selector else "brain"
            if writer not in ("brain", "cerebellum"):
                raise ContractError("selector returned an invalid writer")
            self._writer = writer
        if self._writer is None:
            raise ContractError("hybrid writer was not selected at block opening")
        return self._writer

    @staticmethod
    def _elapsed_ms(start: float, end: float) -> float:
        return max(0.0, (end - start) * 1000.0)

    @staticmethod
    def _dispatch_receipt(value: Any) -> tuple[str, int]:
        if isinstance(value, Mapping):
            status = value.get("execution_status", "unknown_execution")
            executed = value.get("executed_steps", 0)
        elif type(value) is int:
            status = "executed" if value == 1 else "unknown_execution"
            executed = value
        else:
            status = "unknown_execution"
            executed = 0
        if status not in ("executed", "unknown_execution", "rejected"):
            status = "unknown_execution"
        if executed not in (0, 1):
            status, executed = "unknown_execution", 0
        if status != "executed":
            executed = 0
        return status, executed

    def step(self, tick: int) -> dict[str, Any]:
        if tick != len(self.trace):
            raise ContractError("adapter requires monotonic tick order")
        if tick >= self.profile.max_ticks:
            raise ContractError("episode budget exhausted")

        capture_start = self.clock()
        raw_observation = dict(self.capture(tick))
        capture_end = self.clock()
        # The host, not either actor, owns this packet. The actors receive
        # independent read-only copies, while the receipt retains one source
        # stamp and one snapshot digest.
        observation = deepcopy(raw_observation)
        observation["capture_count"] = 1
        observation["fresh"] = True
        observation["frame_index"] = tick
        observation.setdefault("keys", self.profile.observation_keys)
        observation.setdefault("instance_id", "unbound-instance")
        observation.setdefault("source_stamp", {
            "instance_id": observation["instance_id"], "tick": tick,
        })
        if not observation.get("snapshot_id"):
            raise ContractError("capture must supply snapshot_id")
        observation["brain_snapshot_id"] = observation["snapshot_id"]
        observation["cerebellum_snapshot_id"] = observation["snapshot_id"]

        brain_start = self.clock()
        brain_action = normalize_action(self.brain(deepcopy(observation)),
                                        self.profile.action_schema)
        brain_end = self.clock()
        cerebellum_start = self.clock()
        cerebellum_action = normalize_action(
            self.cerebellum(deepcopy(observation)), self.profile.action_schema)
        cerebellum_end = self.clock()
        proposals = {"brain": brain_action, "cerebellum": cerebellum_action}
        writer = self._select_writer(tick, observation, proposals)
        action = proposals[writer]
        action_digest = digest(list(action))

        dispatch_start = self.clock()
        try:
            status, executed = self._dispatch_receipt(self.dispatch(action))
        except Exception:
            # The action may have reached the plant before the exception. Do
            # not retry and do not infer a step count from the exception.
            status, executed = "unknown_execution", 0
        dispatch_end = self.clock()
        row = {
            "tick": tick,
            "request_id": f"open-rua-{tick}",
            "observation": observation,
            "proposals": [
                {"actor": "brain", "action_digest":
                 digest(list(brain_action))},
                {"actor": "cerebellum", "action_digest":
                 digest(list(cerebellum_action))},
            ],
            "writer": writer,
            "action": list(action),
            "action_digest": action_digest,
            "admitted_steps": 1,
            "executed_steps": executed,
            "execution_status": status,
            "clock": {
                "capture_ms": self._elapsed_ms(capture_start, capture_end),
                "brain_ms": self._elapsed_ms(brain_start, brain_end),
                "cerebellum_ms": self._elapsed_ms(cerebellum_start, cerebellum_end),
                "dispatch_ms": self._elapsed_ms(dispatch_start, dispatch_end),
                "control_ms": self._elapsed_ms(capture_start, dispatch_end),
            },
        }
        normalized = validate_tick(row, self.profile)
        self.trace.append(normalized)
        return normalized


