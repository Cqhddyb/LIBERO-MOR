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
ADAPTER_REVISION = "c051004"


class AdapterError(ValueError):
    """Fail-closed API or lifecycle error."""


@dataclass(frozen=True)
class Response:
    """Response compatible with the public RoboRSIBench client contract.

    The first adapter revision exposed ``request_id`` because the internal
    host receipt used that name.  RoboRSIBench policies use ``response.id``
    and ``response.status``.  Keep the old field as a wire-compatible alias,
    but expose the documented names as well so an unmodified Policy can run
    against this host seam.
    """

    result: Any
    request_id: str | None = None
    attachments: tuple[bytes, ...] = ()
    status: str = "completed"

    @property
    def id(self) -> str | None:
        return self.request_id



def _json_safe(value: Any) -> Any:
    if isinstance(value, Response):
        return {
            "result": _json_safe(value.result),
            "request_id": value.request_id,
            "status": value.status,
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


def _encoded_items(values: Mapping[str, Any]) -> tuple[dict[str, Any], tuple[bytes, ...]]:
    """Local frame packet following the documented value/index convention."""
    from io import BytesIO
    items = {}
    attachments = []
    for key, value in values.items():
        if not key.endswith("/rgb") and not hasattr(value, "dtype"):
            _need(not isinstance(value, bytes), "unknown binary sensor encoding")
            items[key] = {"value": value}
            continue
        import numpy as np
        data = BytesIO()
        if key.endswith("/rgb"):
            from PIL import Image
            _need(isinstance(value, np.ndarray) and value.dtype == np.uint8 and
                  value.ndim == 3 and value.shape[2] == 3, "encoded RGB requires uint8 HWC")
            Image.fromarray(value).save(data, format="PNG")
            fmt = "png"
        else:
            _need(isinstance(value, np.ndarray) and value.dtype.kind in "buif", "non-numeric sensor")
            np.save(data, value, allow_pickle=False)
            fmt = "npy"
        items[key] = {"index": len(attachments), "format": fmt, "shape": list(value.shape),
                      "dtype": str(value.dtype)}
        attachments.append(data.getvalue())
    return items, tuple(attachments)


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


class _RequestNamespace:
    """Namespace for the documented ``api.request.status`` helper."""

    def __init__(self, api: "AspireHostApi") -> None:
        self._api = api

    async def status(self, request_id: str) -> Response:
        return await self._api.request_status(request_id)


class _PolicyNamespace:
    """Audit-only program/verification evidence namespace."""

    def __init__(self, api: "AspireHostApi") -> None:
        self._api = api

    async def record(self, kind: str, details: Mapping[str, Any]) -> Response:
        return self._api._record_policy_evidence(kind, details)


class _ModelAttempt:
    """Async context manager for ``api.model.request(...).attempt()``.

    The external service call remains in the policy process.  The host only
    records the policy-owned report on exit, which is exactly the boundary we
    need for an auditable RUA trace without pretending that a self-reported
    external score is authoritative.
    """

    def __init__(self, api: "AspireHostApi", options: Mapping[str, Any],
                 attempt: int) -> None:
        self._api = api
        self._options = dict(options)
        self._attempt = attempt
        self._started = 0.0
        self.report: dict[str, Any] = {"attempt": attempt}

    async def __aenter__(self) -> dict[str, Any]:
        self._started = time.perf_counter()
        return self.report

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        latency_ms = max(0.0, (time.perf_counter() - self._started) * 1000.0)
        report = dict(self.report)
        if exc is not None:
            report["error_type"] = type(exc).__name__
        self._api._record_external_report(
            self._options, report, latency_ms=latency_ms,
        )
        return False


class ModelRequest:
    """Small public-compatible helper returned by ``api.model.request``."""

    def __init__(self, api: "AspireHostApi", options: Mapping[str, Any]) -> None:
        self._api = api
        self._options = dict(options)
        self._attempt_count = 0

    def attempt(self) -> _ModelAttempt:
        self._attempt_count += 1
        return _ModelAttempt(self._api, self._options, self._attempt_count)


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

    async def responses(self, *, images: Sequence[bytes] = (),
                        **options: Any) -> Response:
        return await self._api._model_call("api.model.responses", images=images,
                                           options=options, source="gateway")

    async def begin(self, **options: Any) -> Response:
        return await self._api._model_call("api.model.begin", images=(),
                                           options=options, source="policy")

    async def report(self, **options: Any) -> Response:
        return await self._api._model_call("api.model.report", images=(),
                                           options=options, source="policy")

    def request(self, **options: Any) -> ModelRequest:
        # This is intentionally synchronous.  The public SDK creates a
        # reusable request object here; each ``attempt()`` is the metered send.
        return ModelRequest(self._api, options)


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
        self._model_sequence = 0
        self.policy_available_keys = tuple(host.config.available_keys)
        self.phase = host.config.phase
        self.seed = host.config.seed
        self.robot_name = "robot"
        self.robot = _RobotNamespace(self)
        self.navigation = _NavigationNamespace(self)
        self.request = _RequestNamespace(self)
        self.policy = _PolicyNamespace(self)
        self.model = _ModelNamespace(self)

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
        _need(type(capture_ref) is bool and type(encoded) is bool, "invalid read flags")
        values = self._host.read(key_list, ref=ref)
        observation_ref = _last_ref(self._host)
        _need(observation_ref is not None, "host did not return an observation reference")
        if encoded:
            items, blobs = _encoded_items(values)
            packet = {"frame": self._host.frame, "items": items, "observation_ref": observation_ref}
            return Response(result=packet, request_id=observation_ref, attachments=blobs)
        result = _response_value(values, requested=requested, capture_ref=capture_ref, ref=observation_ref)
        return Response(result=result, request_id=observation_ref)

    async def action(self, action: Any = None, *, qpos: Any = None,
                     valid_mask: Any = None, groups: Any = None,
                     steps: int | None = None, decision_basis: Any = None,
                     capture_ref: bool = True, trajectory: Any = None,
                     **kwargs: Any) -> Response:
        """Submit a documented action while retaining the older generic form."""
        _need(isinstance(capture_ref, bool), "capture_ref must be bool")
        payload: dict[str, Any]
        if isinstance(action, Mapping):
            payload = dict(action)
        elif action is None:
            payload = {}
        else:
            payload = {"action": action}
        for key, value in (("qpos", qpos), ("valid_mask", valid_mask),
                           ("groups", groups), ("trajectory", trajectory),
                           ("decision_basis", decision_basis)):
            if value is not None:
                payload[key] = value
        payload.update(kwargs)
        requested_steps = 1 if steps is None else steps
        try:
            receipt = self._host.action(payload, steps=requested_steps,
                                        capture_ref=capture_ref)
        except HostError as exc:
            raise AdapterError(str(exc)) from exc
        return Response(result=receipt, request_id=receipt.get("request_id"))

    async def request_status(self, request_id: str) -> Response:
        return Response(result=self._host.request_status(request_id), request_id=request_id)

    def _record_policy_evidence(self, kind: str, details: Mapping[str, Any]) -> Response:
        _need(isinstance(details, Mapping), "policy.record details must be a mapping")
        try:
            self._host.record_policy_evidence(kind)
        except HostError as exc:
            raise AdapterError(str(exc)) from exc
        return Response(result={
            "recorded": True,
            "kind": kind,
            "details_sha256": digest(dict(details)),
        })

    def _record_external_report(self, options: Mapping[str, Any],
                                report: Mapping[str, Any], *,
                                latency_ms: float) -> None:
        usage = report.get("usage", {})
        _need(isinstance(usage, Mapping), "model report usage must be a mapping")
        input_tokens = usage.get("input_tokens", 0)
        output_tokens = usage.get("output_tokens", 0)
        for value, name in ((input_tokens, "input_tokens"),
                            (output_tokens, "output_tokens")):
            _need(isinstance(value, int) and not isinstance(value, bool)
                  and value >= 0, f"invalid {name}")
        call_id = ("c051:policy:" + digest({
            "options": dict(options), "report": dict(report),
            "events": len(self._host.events),
        })[:20])
        self._host.record_model_usage({
            "call_id": call_id,
            "method": "api.model.report",
            "source": "policy",
            "prompt_sha256": digest(dict(options)),
            "response_sha256": digest(dict(report)),
            "tokens": input_tokens + output_tokens,
            "latency_ms": float(latency_ms),
        })

    async def done(self, *, reason: str | None = None,
                   include_settled_attempt: bool = False,
                   declaration_source: str = "agent",
                   **kwargs: Any) -> Response:
        _need(isinstance(include_settled_attempt, bool),
              "include_settled_attempt must be bool")
        _need(not kwargs, "unsupported api.done fields")
        result = self._host.done(
            reason=reason, include_settled_attempt=include_settled_attempt,
            declaration_source=declaration_source,
        )
        result = dict(result)
        result.update({"generation": 0, "settled": False})
        return Response(result=result)

    async def give_up(self, *, reason: str | None = None,
                      include_settled_attempt: bool = False,
                      declaration_source: str = "agent",
                      **kwargs: Any) -> Response:
        _need(isinstance(include_settled_attempt, bool),
              "include_settled_attempt must be bool")
        _need(not kwargs, "unsupported api.give_up fields")
        result = self._host.give_up(
            reason=reason, include_settled_attempt=include_settled_attempt,
            declaration_source=declaration_source,
        )
        result = dict(result)
        result.update({"generation": 0, "settled": False})
        return Response(result=result)

    async def close(self) -> None:
        """Compatibility no-op; the host owns the connection lifecycle."""
        return None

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
        # Bind the actual ordered payload, not only the text. Two images can
        # change without the prompt changing. Calls do not append host events.
        _need(all(isinstance(image, bytes) for image in images), "invalid model attachment")
        prompt_sha = digest({"options": options, "images": images}) if images else digest(options)
        self._model_sequence += 1
        identity = digest([method, prompt_sha, self._model_sequence])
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
            tokens = result.get("tokens", 0)
            _need(type(tokens) is int and tokens >= 0, "invalid model token count")
        else:
            value, tokens = result, 0
        call_id = f"c051:model:{identity[:20]}"
        row = {
            "call_id": call_id,
            "method": method,
            "source": source,
            "prompt_sha256": prompt_sha,
            "response_sha256": digest(value),
            "tokens": tokens,
            "latency_ms": elapsed_ms,
        }
        self._host.record_model_usage(row)
        self._host.add_inference_wait(elapsed_ms)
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
    # The in-process adapter exposes ``api.host``.  An isolated Worker only
    # sees the public proxy, so it reports the same invariant through the
    # adapter-owned declaration flag instead of receiving host internals.
    if hasattr(api, "host"):
        declared = any(event.get("op") in ("done", "give_up")
                       for event in api.host.events)
    else:
        declared = bool(getattr(api, "declaration_seen", False))
    _need(declared, "policy finished without an autonomous declaration")
    return result


def _prepare_policy_import_paths(root: Path) -> tuple[str, ...]:
    """Expose only the policy tree's import roots inside the worker process.

    The public RoboRSIBench package keeps ``policy.py`` next to the local
    ``aspire_runtime`` package and an ``upstream`` checkout.  Loading the file
    with ``spec_from_file_location`` alone leaves those imports invisible.  A
    real policy therefore failed before it could reach the host API even
    though the synthetic contract policy passed.  The caller is always the
    isolated worker process; the benchmark host never imports external policy
    code.
    """
    candidates = [root]
    upstream_src = root / "upstream" / "src"
    if upstream_src.is_dir():
        candidates.append(upstream_src)
    upstream = root / "upstream"
    if upstream.is_dir():
        candidates.append(upstream)
    inserted: list[str] = []
    for candidate in candidates:
        value = str(candidate)
        if value not in sys.path:
            sys.path.insert(0, value)
            inserted.append(value)
    return tuple(inserted)


def load_policy_class(policy_root: Path) -> type:
    """Load the declared ``Policy`` class and its local package dependencies.

    This loader is intended for a separately isolated worker process.  The
    contract tests use a synthetic module; the same path also supports the
    real documented layout ``policy.py`` + ``aspire_runtime/`` + ``upstream/``.
    """
    root = Path(policy_root).resolve(strict=True)
    entry = root / "policy.py"
    _need(entry.is_file(), "policy.py is missing")
    _prepare_policy_import_paths(root)
    module_name = "vla_diag_external_aspire_policy"
    spec = importlib.util.spec_from_file_location(
        module_name,
        entry,
        submodule_search_locations=[str(root)],
    )
    _need(spec is not None and spec.loader is not None, "cannot load policy.py")
    module = importlib.util.module_from_spec(spec)
    # Relative imports in a supplied policy package need the package metadata
    # that ``submodule_search_locations`` provides; absolute imports resolve
    # from the explicit policy-root paths above.
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except Exception as exc:
        raise AdapterError(
            f"failed to import external ASPIRE policy: {type(exc).__name__}: {exc}"
        ) from exc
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
        "api_surface": [
            "read", "action", "robot", "navigation", "request.status",
            "policy.record", "model.call", "model.responses", "model.open",
            "model.coding", "model.request", "model.begin", "model.report",
            "done", "give_up", "reset", "submit", "finish", "close",
        ],
        "official_score_imported": False,
    }
    receipt["adapter_sha256"] = digest(receipt)
    return receipt


__all__ = [
    "ADAPTER_REVISION", "AdapterError", "AspireHostApi", "ModelRequest",
    "PROTOCOL", "Response", "build_adapter_receipt", "digest",
    "load_policy_class", "run_policy",
]

