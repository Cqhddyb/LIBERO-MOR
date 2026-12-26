"""Host-owned ASPIRE API adapter for a VLA-Diag RUA worker.

This module deliberately reuses the documented RoboRSIBench/ASPIRE *policy
API shape* (``Response.result``, ``api.read``, ``api.action``, the robot
planning namespace, declaration methods, and Playground/Exam lifecycle), but
keeps VLA-Diag in charge of the physical host and the score boundary.

It is a host adapter seam, not a reimplementation of the private
RoboRSIBench socket protocol.  Once a trusted RoboRSIBench checkout is
available, its ``run_policy(..., connection=...)`` runner can be connected to
the same host-owned methods or an equivalent socket shim.  The contract tests
here intentionally run a small synthetic ``Policy(BasePolicy)``-shaped worker
so that no third-party code, service, simulator, or physical trial is started.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from hashlib import sha256
import importlib.util
import inspect
import json
from pathlib import Path
import sys
import time
from typing import Any, Awaitable, Callable, Mapping, Sequence

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for relative in ("codex-033-rua-aspire", "codex-044-rua-roborsibench-live-host"):
    path = ROOT / relative
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import aspire_external as external  # noqa: E402
from roborsi_live_host import HostConfig, HostError, LiveHost  # noqa: E402


PROTOCOL = "vla-diag-rua-aspire-worker-adapter-v1"
ADAPTER_REVISION = "c051000"


class AdapterError(ValueError):
    """Fail-closed API or lifecycle error."""


@dataclass(frozen=True)
class Response:
    """Minimal response object matching the documented policy API surface."""

    result: Any
    request_id: str | None = None
    attachments: tuple[bytes, ...] = ()



def _json_safe(value: Any) -> Any:
    if isinstance(value, Response):
        return {
            "result": _json_safe(value.result),
            "request_id": value.request_id,
            "attachments": [digest(item) for item in value.attachments],
        }
    if isinstance(value, bytes):
        return {"bytes_sha256": sha256(value).hexdigest(), "length": len(value)}
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return {"type": type(value).__name__, "repr": repr(value)}


def _canonical(value: Any) -> bytes:
    return json.dumps(_json_safe(value), allow_nan=False, sort_keys=True,
                      separators=(",", ":"), ensure_ascii=False).encode("utf-8")



def digest(value: Any) -> str:
    raw = value if isinstance(value, bytes) else _canonical(value)
    return sha256(raw).hexdigest()



def _need(condition: bool, message: str) -> None:
    if not condition:
        raise AdapterError(message)



def _last_ref(host: LiveHost) -> str | None:
    for event in reversed(host.events):
        if event.get("op") in ("read", "action") and event.get("observation_ref"):
            return str(event["observation_ref"])
    return None



def _response_value(value: Any, *, requested: str | Sequence[str],
                    capture_ref: bool, ref: str | None) -> Any:
    if isinstance(requested, str):
        result = value[requested]
    else:
        result = dict(value)
    return (result, ref) if capture_ref else result


class _RobotNamespace:
    def __init__(self, api: "AspireHostApi") -> None:
        self._api = api

    async def plan_ee(self, targets: Mapping[str, Sequence[float]], *,
                      seed_joints: Mapping[str, Sequence[float]] | None = None) -> Response:
        payload = {"targets": dict(targets), "seed_joints": seed_joints}
        return self._api._plan("plan_ee", payload)

    async def plan_motion(self, request: Mapping[str, Any],
                      **kwargs: Any) -> Response:
        payload = {"request": dict(request), **kwargs}
        return self._api._plan("plan_motion", payload)

    async def get_state(self) -> Response:
        return self._api._snapshot("robot.get_state")

    async def move_joints(self, targets: Mapping[str, Any], *, steps: int = 1) -> Response:
        return await self._api.action(
            {"action_type": "joint_target", "targets": dict(targets)},
            steps=steps,
        )


class _NavigationNamespace:
    def __init__(self, api: "AspireHostApi") -> None:
        self._api = api

    async def map(self) -> Response:
        return self._api._snapshot("navigation.map")


class _ModelNamespace:
    """Metering-only model namespace.

    A real host may provide ``model_provider``.  Without one, model requests
    fail instead of silently returning a fabricated answer.  Explicit usage
    rows can still be recorded through ``record_usage`` for a trusted gateway.
    """

    def __init__(self, api: "AspireHostApi") -> None:
        self._api = api
        self._counter = 0

    def _next(self, method: str) -> str:
        self._counter += 1
        return f"c051:{method}:{self._counter:04d}"

    async def call(self, *, images: Sequence[bytes] = (), **options: Any) -> Response:
        return await self._api._model_call("api.model.call", images=images,
                                           options=options,
                                           source="gateway")

    async def open(self, *, role: str = "policy", agent: str = "codex",
                   **settings: Any) -> Response:
        return await self._api._model_call("api.model.open", images=(),
                                           options={"role": role, "agent": agent,
                                                    **settings}, source="gateway")

    async def coding(self, *, handle: str, **options: Any) -> Response:
        return await self._api._model_call("api.model.coding", images=(),
                                           options={"handle": handle, **options},
                                           source="gateway")

    async def request(self, **options: Any) -> Response:
        return await self._api._model_call("api.model.request", images=(),
                                           options=options, source="policy")


class AspireHostApi:
    """Documented ASPIRE-shaped client backed by the VLA-Diag ``LiveHost``.

    ``observation_provider`` and ``action_executor`` are the only physical
    callbacks.  They are owned by the benchmark host; the worker cannot supply
    hidden state or alter denominator decisions.  Optional planner/snapshot/
    model providers are similarly host-owned and must return real evidence in
    a physical run.
    """

    def __init__(self, host: LiveHost, *,
                 observation_provider: Callable[..., Mapping[str, Any]] | None = None,
                 planner_provider: Callable[[str, Mapping[str, Any]], Mapping[str, Any]] | None = None,
                 snapshot_provider: Callable[[str], Mapping[str, Any]] | None = None,
                 model_provider: Callable[[str, Mapping[str, Any], Sequence[bytes]], Any] | None = None) -> None:
        self._host = host
        self._planner_provider = planner_provider
        self._snapshot_provider = snapshot_provider
        self._model_provider = model_provider
        self.policy_available_keys = tuple(host.config.available_keys)
        self.phase = host.config.phase
        self.seed = host.config.seed
        self.robot_name = "robot"
        self.robot = _RobotNamespace(self)
        self.navigation = _NavigationNamespace(self)
        self.model = _ModelNamespace(self)
        self._captured: dict[str, Mapping[str, Any]] = {}

    @property
    def remaining_steps(self) -> int:
        return self._host.remaining_steps

    @property
    def frame(self) -> int:
        return self._host.frame

    @property
    def host(self) -> LiveHost:
        return self._host

    async def read(self, keys: str | Sequence[str], *, ref: str | None = None,
                   capture_ref: bool = False, encoded: bool = False) -> Response:
        requested: str | list[str]
        if isinstance(keys, str):
            requested = keys
            key_list = [keys]
        else:
            key_list = list(keys)
            requested = key_list
        _need(key_list and all(isinstance(key, str) and key for key in key_list),
              "api.read requires non-empty string keys")
        _need(len(key_list) == len(set(key_list)), "api.read keys must be unique")
        if ref is not None:
            _need(ref == _last_ref(self._host),
                  "historical observation refs are not available in this host adapter")
        values = self._host.read(key_list)
        observation_ref = _last_ref(self._host)
        _need(observation_ref is not None, "host did not return an observation reference")
        self._captured[observation_ref] = dict(values)
        if encoded:
            result = {
                "frame": self._host.frame,
                "items": dict(values),
                "observation_ref": observation_ref,
            }
        else:
            result = _response_value(values, requested=requested,
                                     capture_ref=capture_ref, ref=observation_ref)
            # ``_response_value`` already attaches the ref for capture_ref.
            return Response(result=result, request_id=observation_ref)
        if capture_ref:
            result = (result, observation_ref)
        return Response(result=result, request_id=observation_ref)

    async def action(self, action: Any = None, *, steps: int = 1,
                     groups: Any = None, trajectory: Any = None,
                     **kwargs: Any) -> Response:
        payload: dict[str, Any]
        if isinstance(action, Mapping):
            payload = dict(action)
        elif action is None:
            payload = {}
        else:
            payload = {"action": action}
        for key, value in (("groups", groups), ("trajectory", trajectory)):
            if value is not None:
                payload[key] = value
        payload.update(kwargs)
        try:
            receipt = self._host.action(payload, steps=steps)
        except HostError as exc:
            raise AdapterError(str(exc)) from exc
        return Response(result=receipt, request_id=receipt.get("request_id"))

    async def request_status(self, request_id: str) -> Response:
        return Response(result=self._host.request_status(request_id), request_id=request_id)

    async def done(self, *, reason: str | None = None,
                   declaration_source: str = "agent", **kwargs: Any) -> Response:
        _need(not kwargs, "unsupported api.done fields")
        return Response(result=self._host.done(reason=reason,
                                               declaration_source=declaration_source))

    async def give_up(self, *, reason: str | None = None,
                      declaration_source: str = "agent", **kwargs: Any) -> Response:
        _need(not kwargs, "unsupported api.give_up fields")
        return Response(result=self._host.give_up(reason=reason,
                                                  declaration_source=declaration_source))

    async def reset(self, *, seed_mode: str = "same", **kwargs: Any) -> Response:
        _need(seed_mode in ("same", "random"), "invalid seed_mode")
        _need(not kwargs, "unsupported api.reset fields")
        try:
            self._host.reset()
        except HostError as exc:
            raise AdapterError(str(exc)) from exc
        return Response(result={"reset": True, "seed_mode": seed_mode})

    async def finish(self, *, status: str | None = None,
                     declaration_source: str | None = None, **kwargs: Any) -> Response:
        _need(not kwargs, "unsupported api.finish fields")
        try:
            self._host.finish(status=status, declaration_source=declaration_source)
        except HostError as exc:
            raise AdapterError(str(exc)) from exc
        return Response(result={"finished": True, "status": status})

    async def submit(self, status: str | None = None, *, generation: int | None = None,
                     reason: str | None = None,
                     declaration_source: str | None = None) -> Response:
        _need(status in (None, "done", "give_up"), "invalid submission status")
        _need(generation is None or (isinstance(generation, int) and generation >= 0),
              "invalid generation")
        if status is not None and not any(
            event.get("op") in ("done", "give_up") for event in self._host.events
        ):
            if status == "done":
                await self.done(reason=reason, declaration_source=declaration_source or "agent")
            else:
                await self.give_up(reason=reason, declaration_source=declaration_source or "agent")
        return await self.finish(status=status, declaration_source=declaration_source)

    def _plan(self, op: str, payload: Mapping[str, Any]) -> Response:
        _need(self._planner_provider is not None,
              f"{op} requested but no host planner is bound")
        try:
            result = dict(self._planner_provider(op, payload))
        except Exception as exc:  # host provider failure is surfaced, not hidden
            raise AdapterError(f"{op} host planner failed: {exc}") from exc
        event = self._host.plan(op)
        result.setdefault("host_receipt", event)
        return Response(result=result)

    def _snapshot(self, op: str) -> Response:
        _need(self._snapshot_provider is not None,
              f"{op} requested but no host snapshot provider is bound")
        try:
            result = dict(self._snapshot_provider(op))
        except Exception as exc:
            raise AdapterError(f"{op} host snapshot failed: {exc}") from exc
        event = self._host.snapshot(op)
        result.setdefault("host_receipt", event)
        return Response(result=result)

    async def _model_call(self, method: str, *, images: Sequence[bytes],
                          options: Mapping[str, Any], source: str) -> Response:
        _need(self._model_provider is not None,
              f"{method} requested but no host model provider is bound")
        started = time.perf_counter()
        try:
            result = self._model_provider(method, options, images)
            if inspect.isawaitable(result):
                result = await result
        except Exception as exc:
            raise AdapterError(f"{method} host model call failed: {exc}") from exc
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        if isinstance(result, Mapping) and "result" in result:
            value = result.get("result")
            tokens = int(result.get("tokens", 0))
        else:
            value, tokens = result, 0
        call_id = f"c051:model:{digest({'method': method, 'options': options, 'time': len(self._host.events)})[:20]}"
        row = {
            "call_id": call_id,
            "method": method,
            "source": source,
            "prompt_sha256": digest(options),
            "response_sha256": digest(value),
            "tokens": tokens,
            "latency_ms": elapsed_ms,
        }
        self._host.record_model_usage(row)
        return Response(result=value, request_id=call_id)

    def record_usage(self, row: Mapping[str, Any]) -> None:
        """Record a trusted pre-metered row without changing its source."""
        self._host.record_model_usage(row)


async def run_policy(policy_type: type, api: AspireHostApi, *,
                     policy_config: Mapping[str, Any] | None = None) -> Any:
    """Run a ``Policy(BasePolicy)``-shaped worker against the host API.

    The real RoboRSIBench ``run_policy`` remains the authoritative process
    runner.  This helper is the adapter's deterministic seam: it invokes only
    ``handshake`` and ``interact`` and never starts services or a simulator.
    """
    _need(isinstance(policy_type, type), "policy_type must be a class")
    worker = policy_type(api)
    if policy_config is not None:
        setattr(worker, "policy_config", dict(policy_config))
    handshake = getattr(worker, "handshake", None)
    if handshake is not None:
        returned = handshake()
        if inspect.isawaitable(returned):
            returned = await returned
        if returned is not None:
            _need(tuple(returned) == tuple(api.policy_available_keys),
                  "policy handshake returned a different authorization set")
    interact = getattr(worker, "interact", None)
    _need(callable(interact), "Policy must implement interact()")
    result = interact()
    if inspect.isawaitable(result):
        result = await result
    _need(any(event.get("op") in ("done", "give_up") for event in api.host.events),
          "policy finished without an autonomous declaration")
    return result


def load_policy_class(policy_root: Path) -> type:
    """Load only the declared ``Policy`` class from an external policy tree.

    This loader is intended for a separately isolated worker process.  The
    contract tests use a synthetic module and do not import third-party code.
    """
    root = Path(policy_root).resolve(strict=True)
    entry = root / "policy.py"
    _need(entry.is_file(), "policy.py is missing")
    spec = importlib.util.spec_from_file_location("vla_diag_external_aspire_policy", entry)
    _need(spec is not None and spec.loader is not None, "cannot load policy.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    policy_type = getattr(module, "Policy", None)
    _need(isinstance(policy_type, type), "policy.py must export class Policy")
    return policy_type


def build_adapter_receipt(*, policy_root: Path, task: Mapping[str, Any],
                          phase: str, seed: int,
                          available_keys: Sequence[str], step_budget: int,
                          observation_provider: Callable[[int, tuple[str, ...]], Mapping[str, Any]],
                          action_executor: Callable[[Mapping[str, Any], int], Any],
                          policy_type: type,
                          independent_check_passed: bool,
                          planner_provider: Callable[[str, Mapping[str, Any]], Mapping[str, Any]] | None = None,
                          snapshot_provider: Callable[[str], Mapping[str, Any]] | None = None,
                          model_provider: Callable[[str, Mapping[str, Any], Sequence[bytes]], Any] | None = None,
                          policy_config: Mapping[str, Any] | None = None,
                          policy_id: str = "aspire-policy") -> dict[str, Any]:
    task_value = dict(task)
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
    api = AspireHostApi(host, planner_provider=planner_provider,
                        snapshot_provider=snapshot_provider,
                        model_provider=model_provider)
    result = asyncio.run(run_policy(policy_type, api, policy_config=policy_config))
    receipt = host.build_receipt(independent_check_passed=independent_check_passed,
                                 task=task_value)
    trace = receipt["trace"]
    external.validate_trace(trace, manifest=manifest)
    receipt["adapter"] = {
        "protocol": PROTOCOL,
        "revision": ADAPTER_REVISION,
        "worker_return_digest": digest(result),
        "api_surface": ["read", "action", "robot", "navigation", "request_status",
                        "model", "done", "give_up", "reset", "submit", "finish"],
        "official_score_imported": False,
    }
    receipt["adapter_sha256"] = digest(receipt)
    return receipt


__all__ = [
    "ADAPTER_REVISION", "AdapterError", "AspireHostApi", "PROTOCOL", "Response",
    "build_adapter_receipt", "digest", "load_policy_class", "run_policy",
]

