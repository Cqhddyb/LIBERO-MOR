"""Loopback Worker IPC for a real ASPIRE-shaped RUA policy.

This package adds the missing process boundary between the VLA-Diag host and
an external ``Policy(BasePolicy)`` worker.  The host owns observations,
actions, timing, and the score boundary; the child process owns only the
policy code and a narrow JSONL proxy of the public ASPIRE API.

It is intentionally score-free.  The end-to-end test uses a synthetic policy
and proves process isolation, permissioned reads, action receipts, and the
normal declaration path.  A physical episode still needs the real
RoboRSIBench runner/services, an independent checker, and CPU/no-render
replay before it can be admitted.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
from dataclasses import dataclass
import json
import os
from pathlib import Path
import secrets
import sys
import time
from typing import Any, Mapping, Sequence

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for relative in (
    "codex-033-rua-aspire",
    "codex-044-rua-roborsibench-live-host",
    "codex-051-rua-aspire-worker-adapter",
):
    path = ROOT / relative
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import aspire_external as external  # noqa: E402
from aspire_worker_adapter import (  # noqa: E402
    ADAPTER_REVISION,
    AdapterError,
    Response,
    AspireHostApi,
    digest,
    load_policy_class,
    run_policy,
)
from roborsi_live_host import HostConfig, LiveHost  # noqa: E402


PROTOCOL = "vla-diag-rua-aspire-worker-ipc-v1"
IPC_REVISION = "c060002"
MAX_MESSAGE = 8 * 1024 * 1024
PUBLIC_METHODS = frozenset({
    "read", "action", "done", "give_up", "close", "reset", "finish", "submit",
    "robot.plan_ee", "robot.plan_motion", "robot.get_state", "robot.move_joints",
    "navigation.map", "request.status", "policy.record", "model.call", "model.open",
    "model.coding", "model.responses", "model.begin", "model.report",
})
DEFAULT_TIMEOUT_S = 120.0


class IpcError(RuntimeError):
    """Fail-closed transport or worker error."""


def _pack(value: Any) -> Any:
    """Convert public API values into deterministic JSON-safe values."""
    if isinstance(value, RemoteResponse):
        return {
            "__vla_diag_type__": "response",
            "result": _pack(value.result),
            "id": value.id,
            "status": value.status,
            "attachments": [_pack(item) for item in value.attachments],
        }
    if isinstance(value, Response):
        return {
            "__vla_diag_type__": "response",
            "result": _pack(value.result),
            "id": value.id,
            "status": value.status,
            "attachments": [_pack(item) for item in value.attachments],
        }
    if isinstance(value, bytes):
        return {
            "__vla_diag_type__": "bytes",
            "base64": base64.b64encode(value).decode("ascii"),
        }
    if isinstance(value, tuple):
        return {"__vla_diag_type__": "tuple", "items": [_pack(item) for item in value]}
    if isinstance(value, Mapping):
        return {str(key): _pack(item) for key, item in value.items()}
    if isinstance(value, (list, set, frozenset)):
        return [_pack(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if getattr(value, "ndim", None) == 3 and str(getattr(value, "dtype", "")) == "uint8" and value.shape[2] == 3:
        return {"__vla_diag_type__": "rgb8", "shape": list(value.shape),
                "base64": base64.b64encode(value.tobytes(order="C")).decode("ascii")}
    # numpy arrays and scalar-like values are common in robot policies.  The
    # host deliberately receives a plain JSON list/scalar, never a live object.
    tolist = getattr(value, "tolist", None)
    if callable(tolist):
        return {"__vla_diag_type__": "array", "items": _pack(tolist())}
    raise IpcError(f"value is not JSON-safe: {type(value).__name__}")


def _unpack(value: Any) -> Any:
    if isinstance(value, list):
        return [_unpack(item) for item in value]
    if not isinstance(value, Mapping):
        return value
    kind = value.get("__vla_diag_type__")
    if kind == "bytes":
        return base64.b64decode(value["base64"].encode("ascii"), validate=True)
    if kind == "tuple":
        return tuple(_unpack(item) for item in value["items"])
    if kind == "rgb8":
        import numpy as np
        dims = value.get("shape")
        if not (isinstance(dims, list) and len(dims) == 3 and dims[-1] == 3
                and all(type(n) is int and 0 < n <= MAX_MESSAGE for n in dims)):
            raise IpcError("invalid RGB dimensions")
        raw = base64.b64decode(value["base64"].encode("ascii"), validate=True)
        if len(raw) != dims[0] * dims[1] * 3:
            raise IpcError("RGB length mismatch")
        return np.frombuffer(raw, dtype=np.uint8).reshape(dims).copy()
    if kind == "array":
        return _unpack(value["items"])
    if kind == "response":
        attachments = tuple(_unpack(item) for item in value.get("attachments", []))
        return RemoteResponse(
            result=_unpack(value.get("result")),
            request_id=value.get("id"),
            status=value.get("status", "completed"),
            attachments=attachments,
        )
    return {str(key): _unpack(item) for key, item in value.items()}


async def _send(writer: asyncio.StreamWriter, message: Mapping[str, Any]) -> None:
    try:
        payload = json.dumps(_pack(dict(message)), allow_nan=False,
                             sort_keys=True, separators=(",", ":")).encode("utf-8") + b"\n"
    except (TypeError, ValueError, IpcError) as exc:
        raise IpcError(f"cannot encode IPC message: {exc}") from exc
    if len(payload) > MAX_MESSAGE:
        raise IpcError("IPC message exceeds 8 MiB limit")
    writer.write(payload)
    await writer.drain()


async def _receive(reader: asyncio.StreamReader) -> dict[str, Any]:
    try:
        line = await reader.readline()
    except ValueError as exc:
        raise IpcError("IPC stream limit exceeded") from exc
    if not line:
        raise IpcError("IPC peer closed before sending a message")
    if len(line) > MAX_MESSAGE:
        raise IpcError("IPC message exceeds 8 MiB limit")
    try:
        value = json.loads(line.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise IpcError("IPC message is not valid JSON") from exc
    value = _unpack(value)
    if not isinstance(value, dict):
        raise IpcError("IPC message must be an object")
    return value


@dataclass(frozen=True)
class RemoteResponse:
    result: Any
    request_id: str | None = None
    status: str = "completed"
    attachments: tuple[bytes, ...] = ()

    @property
    def id(self) -> str | None:
        return self.request_id


class _RemoteClient:
    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.reader = reader
        self.writer = writer
        self._next_id = 0
        self._lock = asyncio.Lock()
        self.state: dict[str, Any] = {}

    async def call(self, path: str, *args: Any, **kwargs: Any) -> Any:
        async with self._lock:
            request_id = self._next_id
            self._next_id += 1
            await _send(self.writer, {
                "kind": "call",
                "id": request_id,
                "path": path,
                "args": list(args),
                "kwargs": kwargs,
            })
            response = await _receive(self.reader)
        if response.get("kind") == "error":
            raise IpcError(f"host rejected {path}: {response.get('error', 'unknown error')}")
        if response.get("kind") != "return" or response.get("id") != request_id:
            raise IpcError(f"IPC response mismatch for {path}")
        state = response.get("state")
        if isinstance(state, Mapping):
            self.state.update(state)
        return response.get("result")


class _RemoteNamespace:
    def __init__(self, client: _RemoteClient, prefix: str) -> None:
        self._client = client
        self._prefix = prefix

    def __getattr__(self, name: str):
        if name.startswith("_"):
            raise AttributeError(name)
        path = f"{self._prefix}.{name}"

        async def invoke(*args: Any, **kwargs: Any) -> Any:
            return await self._client.call(path, *args, **kwargs)

        return invoke


class _RemoteAttempt:
    def __init__(self, client: _RemoteClient, token: str) -> None:
        self._client = client
        self._request_token = token
        self._attempt_token: str | None = None
        self._value: Any = None

    async def __aenter__(self) -> Any:
        value = await self._client.call(
            "model.request.attempt.enter", request_token=self._request_token,
        )
        if not isinstance(value, Mapping) or not isinstance(value.get("attempt_token"), str):
            raise IpcError("host returned an invalid model attempt token")
        self._attempt_token = value["attempt_token"]
        self._value = value.get("value")
        return self._value

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        if self._attempt_token is None:
            return False
        await self._client.call(
            "model.request.attempt.exit",
            request_token=self._request_token,
            attempt_token=self._attempt_token,
            exc_type=None if exc_type is None else str(exc_type),
            exc=None if exc is None else repr(exc),
            report=self._value,
        )
        return False


class _RemoteModelRequest:
    def __init__(self, client: _RemoteClient, token: str) -> None:
        self._client = client
        self._token = token

    def attempt(self) -> _RemoteAttempt:
        return _RemoteAttempt(self._client, self._token)


class _RemoteModelNamespace(_RemoteNamespace):
    def __init__(self, client: _RemoteClient) -> None:
        super().__init__(client, "model")

    def request(self, **options: Any) -> _RemoteModelRequest:
        async def obtain() -> Any:
            return await self._client.call("model.request", **options)

        # ASPIRE's public request() is intentionally synchronous.  A policy
        # calls request(...).attempt() before entering the async context.  The
        # event-loop-safe token is therefore acquired lazily by a small proxy
        # that the host resolves on first __aenter__.
        return _LazyRemoteModelRequest(self._client, options, obtain)


class _LazyRemoteModelRequest:
    def __init__(self, client: _RemoteClient, options: Mapping[str, Any], obtain: Any) -> None:
        self._client = client
        self._options = dict(options)
        self._token: str | None = None
        self._obtain = obtain

    def attempt(self) -> _RemoteAttempt:
        return _LazyRemoteAttempt(self)


class _LazyRemoteAttempt:
    def __init__(self, request: _LazyRemoteModelRequest) -> None:
        self._request = request
        self._inner: _RemoteAttempt | None = None

    async def __aenter__(self) -> Any:
        token = await self._request._obtain()
        if not isinstance(token, Mapping) or not isinstance(token.get("request_token"), str):
            raise IpcError("host returned an invalid model request token")
        self._request._token = token["request_token"]
        self._inner = _RemoteAttempt(self._request._client, self._request._token)
        return await self._inner.__aenter__()

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        if self._inner is None:
            return False
        return await self._inner.__aexit__(exc_type, exc, tb)


class RemoteAspireApi:
    """The child-process view of the public ASPIRE API."""

    def __init__(self, client: _RemoteClient, hello: Mapping[str, Any]) -> None:
        self._client = client
        self.policy_available_keys = tuple(hello["policy_available_keys"])
        self.phase = hello["phase"]
        self.seed = hello["seed"]
        self.robot_name = hello.get("robot_name", "robot")
        self._client.state.update({
            "remaining_steps": hello.get("remaining_steps"),
            "frame": hello.get("frame", 0),
        })
        self.declaration_seen = False
        self.robot = _RemoteNamespace(client, "robot")
        self.navigation = _RemoteNamespace(client, "navigation")
        self.request = _RemoteNamespace(client, "request")
        self.policy = _RemoteNamespace(client, "policy")
        self.model = _RemoteModelNamespace(client)

    @property
    def remaining_steps(self) -> int | None:
        return self._client.state.get("remaining_steps")

    @property
    def frame(self) -> int:
        return int(self._client.state.get("frame", 0))

    async def read(self, keys: str | Sequence[str], **kwargs: Any) -> Any:
        return await self._client.call("read", keys, **kwargs)

    async def action(self, action: Any = None, **kwargs: Any) -> Any:
        return await self._client.call("action", action, **kwargs)

    async def done(self, **kwargs: Any) -> Any:
        result = await self._client.call("done", **kwargs)
        self.declaration_seen = True
        return result

    async def give_up(self, **kwargs: Any) -> Any:
        result = await self._client.call("give_up", **kwargs)
        self.declaration_seen = True
        return result

    async def close(self) -> Any:
        return await self._client.call("close")

    async def reset(self, **kwargs: Any) -> Any:
        return await self._client.call("reset", **kwargs)

    async def finish(self, **kwargs: Any) -> Any:
        return await self._client.call("finish", **kwargs)

    async def submit(self, status: str | None = None, **kwargs: Any) -> Any:
        return await self._client.call("submit", status, **kwargs)


class _HostDispatcher:
    def __init__(self, api: AspireHostApi) -> None:
        self.api = api
        self._requests: dict[str, Any] = {}
        self._attempts: dict[str, Any] = {}
        self._counter = 0

    @staticmethod
    def _resolve(root: Any, path: str) -> Any:
        if path not in PUBLIC_METHODS:
            raise IpcError("method not part of worker API")
        value = root
        for component in path.split("."):
            value = getattr(value, component)
        return value

    async def call(self, path: str, args: Sequence[Any], kwargs: Mapping[str, Any]) -> Any:
        if path == "model.request":
            request = self.api.model.request(**dict(kwargs))
            token = f"c060:request:{self._counter}"
            self._counter += 1
            self._requests[token] = request
            return {"request_token": token}
        if path == "model.request.attempt.enter":
            token = kwargs.get("request_token")
            request = self._requests.get(token)
            if request is None:
                raise IpcError("unknown model request token")
            attempt = request.attempt()
            result = attempt.__aenter__()
            if asyncio.iscoroutine(result):
                result = await result
            attempt_token = f"c060:attempt:{self._counter}"
            self._counter += 1
            self._attempts[attempt_token] = attempt
            return {"attempt_token": attempt_token, "value": result}
        if path == "model.request.attempt.exit":
            request_token = kwargs.get("request_token")
            attempt_token = kwargs.get("attempt_token")
            attempt = self._attempts.pop(attempt_token, None)
            if attempt is None:
                raise IpcError("unknown model attempt token")
            report = kwargs.get("report")
            if isinstance(report, Mapping):
                attempt.report.update(dict(report))
            result = attempt.__aexit__(
                None if kwargs.get("exc_type") is None else RuntimeError,
                None if kwargs.get("exc") is None else RuntimeError("remote worker error"),
                None,
            )
            if asyncio.iscoroutine(result):
                await result
            return {"closed": True, "request_token": request_token,
                    "attempt_token": attempt_token}

        target = self._resolve(self.api, path)
        result = target(*args, **dict(kwargs))
        if asyncio.iscoroutine(result):
            result = await result
        return result


async def _serve_one(
    reader: asyncio.StreamReader,
    writer: asyncio.StreamWriter,
    *,
    dispatcher: _HostDispatcher,
    token: str,
    hello: Mapping[str, Any],
    closed: asyncio.Future[None],
) -> None:
    peer = writer.get_extra_info("peername")
    try:
        first = await _receive(reader)
        if first.get("kind") != "auth" or first.get("token") != token:
            raise IpcError("worker authentication failed")
        await _send(writer, {"kind": "hello", **dict(hello)})
        while True:
            try:
                message = await _receive(reader)
            except IpcError as exc:
                if "closed before" in str(exc):
                    break
                raise
            if message.get("kind") == "worker_done":
                break
            if message.get("kind") != "call":
                raise IpcError("unexpected worker message")
            request_id = message.get("id")
            try:
                result = await dispatcher.call(
                    str(message.get("path")),
                    message.get("args", []),
                    message.get("kwargs", {}),
                )
            except Exception as exc:  # host errors are returned, never hidden
                await _send(writer, {
                    "kind": "error", "id": request_id,
                    "error": f"{type(exc).__name__}: {exc}",
                })
            else:
                await _send(writer, {
                    "kind": "return", "id": request_id, "result": result,
                    "state": {
                        "frame": dispatcher.api.frame,
                        "remaining_steps": dispatcher.api.remaining_steps,
                    },
                })
    except Exception as exc:
        try:
            await _send(writer, {"kind": "error", "id": None,
                                 "error": f"{type(exc).__name__}: {exc}"})
        except Exception:
            pass
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass
        if not closed.done():
            closed.set_result(None)


async def _worker_main(*, host: str, port: int, token: str,
                       policy_root: Path) -> int:
    reader, writer = await asyncio.open_connection(host, port, limit=MAX_MESSAGE)
    await _send(writer, {"kind": "auth", "token": token, "protocol": PROTOCOL})
    hello = await _receive(reader)
    if hello.get("kind") != "hello":
        raise IpcError("host did not send hello")
    client = _RemoteClient(reader, writer)
    policy_type = load_policy_class(policy_root)
    api = RemoteAspireApi(client, hello)
    try:
        result = await run_policy(policy_type, api)
    except Exception as exc:
        try:
            await _send(writer, {"kind": "worker_error", "error": f"{type(exc).__name__}: {exc}"})
        except Exception:
            pass
        raise
    await _send(writer, {"kind": "worker_done", "result": result})
    writer.close()
    await writer.wait_closed()
    return 0


async def _run_external_policy_async(
    *,
    policy_root: Path,
    task: Mapping[str, Any],
    phase: str,
    seed: int,
    available_keys: Sequence[str],
    step_budget: int,
    observation_provider: Any,
    action_executor: Any,
    independent_check_passed: bool,
    planner_provider: Any = None,
    snapshot_provider: Any = None,
    model_provider: Any = None,
    policy_id: str = "aspire-policy",
    python_executable: str | None = None,
    timeout_s: float = DEFAULT_TIMEOUT_S,
) -> dict[str, Any]:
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
    token = secrets.token_urlsafe(24)
    loop = asyncio.get_running_loop()
    closed: asyncio.Future[None] = loop.create_future()
    dispatcher = _HostDispatcher(api)
    connection: asyncio.Future[None] = loop.create_future()
    hello = {
        "protocol": PROTOCOL,
        "ipc_revision": IPC_REVISION,
        "policy_available_keys": list(api.policy_available_keys),
        "phase": api.phase,
        "seed": api.seed,
        "robot_name": api.robot_name,
        "remaining_steps": api.remaining_steps,
        "frame": api.frame,
    }

    async def handler(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        if connection.done():
            writer.close()
            await writer.wait_closed()
            return
        connection.set_result(None)
        await _serve_one(reader, writer, dispatcher=dispatcher, token=token,
                          hello=hello, closed=closed)

    server = await asyncio.start_server(handler, host="127.0.0.1", port=0, limit=MAX_MESSAGE)
    socket = server.sockets[0]
    port = int(socket.getsockname()[1])
    executable = python_executable or sys.executable
    command = [
        executable, str(Path(__file__).resolve()), "--worker",
        "--host", "127.0.0.1", "--port", str(port), f"--token={token}",
        "--policy-root", str(Path(policy_root).resolve()),
    ]
    environment = os.environ.copy()
    environment["VLA_DIAG_ASPIRE_IPC"] = PROTOCOL
    process = await asyncio.create_subprocess_exec(
        *command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        env=environment,
    )
    # Drain stdout/stderr during execution. A child which exits before it
    # connects (including an argument error) must not look like a timeout.
    output = asyncio.create_task(process.communicate())
    try:
        done, _ = await asyncio.wait([output, connection], timeout=timeout_s,
                                     return_when=asyncio.FIRST_COMPLETED)
        if not done:
            raise TimeoutError("worker connection timed out")
        stdout, stderr = await asyncio.wait_for(asyncio.shield(output), timeout=timeout_s)
    except BaseException:
        if process.returncode is None:
            process.kill()
        await output
        raise
    finally:
        server.close()
        await server.wait_closed()
    if process.returncode != 0:
        detail = stderr.decode("utf-8", errors="replace").strip()
        if not detail:
            detail = stdout.decode("utf-8", errors="replace").strip()
        raise IpcError(f"external ASPIRE worker exited {process.returncode}: {detail}")

    if not connection.done():
        raise IpcError("worker exited before connecting")
    trace = host.build_trace(independent_check_passed=independent_check_passed)
    external.validate_trace(trace, manifest=manifest)
    receipt = host.build_receipt(independent_check_passed=independent_check_passed,
                                 task=task_value)
    receipt["manifest"] = manifest
    receipt["transport"] = {
        "protocol": PROTOCOL,
        "revision": IPC_REVISION,
        "process_isolated": True,
        "loopback": True,
        "worker_returncode": process.returncode,
        "worker_stdout_sha256": digest(stdout),
        "worker_stderr_sha256": digest(stderr),
        "official_score_imported": False,
    }
    receipt["receipt_sha256"] = digest(receipt)
    return receipt


def run_external_policy(**kwargs: Any) -> dict[str, Any]:
    """Run an external Policy in a child process and return a score-free receipt."""
    return asyncio.run(_run_external_policy_async(**kwargs))


def _worker_cli(args: argparse.Namespace) -> int:
    return asyncio.run(_worker_main(
        host=args.host, port=args.port, token=args.token,
        policy_root=Path(args.policy_root),
    ))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int)
    parser.add_argument("--token")
    parser.add_argument("--policy-root", type=Path)
    args = parser.parse_args(argv)
    if not args.worker:
        print(json.dumps({
            "protocol": PROTOCOL,
            "revision": IPC_REVISION,
            "score_boundary": {"physical_trials": 0, "model_scores": 0,
                               "official_score_imported": False},
        }, indent=2, sort_keys=True))
        return 0
    if args.port is None or not args.token or args.policy_root is None:
        parser.error("--worker requires --port, --token and --policy-root")
    return _worker_cli(args)


__all__ = [
    "IPC_REVISION", "IpcError", "PROTOCOL", "RemoteAspireApi",
    "RemoteResponse", "run_external_policy",
]


if __name__ == "__main__":
    raise SystemExit(main())
