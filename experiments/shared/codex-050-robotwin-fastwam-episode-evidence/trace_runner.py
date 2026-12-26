"""Instrument the official RoboTwin/XPolicyLab evaluator without changing it.

The wrapper imports the pinned evaluator, replaces only the evaluator's
``eval_remote_policy`` callback with a tracing decorator, and leaves task setup,
policy RPC, action conversion, and the official success flag untouched.  The
trace is evidence, not a score: VLA-Diag still needs an independent checker and
no-render replay before an episode can enter a Diagnostic Card.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import importlib
import json
import math
import os
from pathlib import Path
import sys
import time
from typing import Any, Mapping


PROTOCOL = "vla-diag-robotwin-fastwam-episode-evidence-v1"
ADAPTER_REVISION = "c050000"


def _canonical(value: Any) -> bytes:
    return json.dumps(value, allow_nan=False, sort_keys=True,
                      separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def digest(value: Any) -> str:
    raw = value if isinstance(value, bytes) else _canonical(value)
    return sha256(raw).hexdigest()


def _finite_float(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def summarize(value: Any, *, depth: int = 0, max_items: int = 16) -> Any:
    """Return a JSON-safe, non-lossy-enough summary for an observation/RPC value."""
    if depth > 3:
        return {"kind": type(value).__name__, "truncated": True}

    try:
        import numpy as np
    except ImportError:  # pragma: no cover - the remote RoboTwin env has NumPy
        np = None

    if np is not None and isinstance(value, np.ndarray):
        flat = value.reshape(-1) if value.size else value
        summary: dict[str, Any] = {
            "kind": "ndarray",
            "shape": list(value.shape),
            "dtype": str(value.dtype),
            "bytes": int(value.nbytes),
        }
        try:
            summary["sha256"] = digest(value.tobytes())
        except (TypeError, ValueError):
            summary["sha256"] = digest(repr(value))
        if value.size and value.dtype.kind in "biufc":
            try:
                summary["min"] = _finite_float(np.nanmin(value))
                summary["max"] = _finite_float(np.nanmax(value))
            except (TypeError, ValueError):
                pass
        if value.size and value.size <= max_items and value.dtype.kind in "biufc":
            try:
                summary["values"] = value.tolist()
            except (TypeError, ValueError):
                pass
        return summary

    if isinstance(value, Mapping):
        items = sorted(((str(key), item) for key, item in value.items()), key=lambda pair: pair[0])
        return {
            "kind": "mapping",
            "keys": [key for key, _ in items],
            "values": {
                key: summarize(item, depth=depth + 1, max_items=max_items)
                for key, item in items[:max_items]
            },
            "truncated": len(items) > max_items,
        }

    if isinstance(value, (list, tuple)):
        return {
            "kind": type(value).__name__,
            "length": len(value),
            "values": [
                summarize(item, depth=depth + 1, max_items=max_items)
                for item in value[:max_items]
            ],
            "truncated": len(value) > max_items,
        }

    if isinstance(value, (str, int, bool)) or value is None:
        return value
    number = _finite_float(value)
    if number is not None:
        return number
    return {"kind": type(value).__name__, "repr": repr(value)[:512]}


def _action_vector(value: Any) -> list[float] | None:
    try:
        import numpy as np
        array = np.asarray(value, dtype=np.float64).reshape(-1)
        if not np.isfinite(array).all():
            return None
        return [float(item) for item in array.tolist()]
    except (ImportError, TypeError, ValueError):
        return None


class TraceRecorder:
    """Canonical per-run trace recorder; it never decides success."""

    def __init__(self, path: str | Path, metadata: Mapping[str, Any]) -> None:
        self.path = Path(path).expanduser().resolve()
        self.metadata = dict(metadata)
        self.started_ns = time.time_ns()
        self.monotonic_started = time.perf_counter()
        self.events: list[dict[str, Any]] = []
        self.outcome: dict[str, Any] = {}

    def _event(self, kind: str, **fields: Any) -> None:
        self.events.append({
            "index": len(self.events),
            "kind": kind,
            "wall_ns": time.time_ns(),
            "elapsed_s": time.perf_counter() - self.monotonic_started,
            **fields,
        })

    def observation(self, value: Any, *, elapsed_s: float) -> None:
        self._event("observation", elapsed_s=elapsed_s, summary=summarize(value))

    def rpc(self, name: str, *, elapsed_s: float, result: Any = None,
            error: BaseException | None = None) -> None:
        self._event(
            "policy_rpc",
            name=str(name),
            elapsed_s=elapsed_s,
            ok=error is None,
            result_summary=None if error is not None else summarize(result),
            error=None if error is None else {
                "type": type(error).__name__,
                "message": str(error)[:1000],
            },
        )

    def action(self, value: Any, call_args: tuple[Any, ...], call_kwargs: Mapping[str, Any],
               *, elapsed_s: float, result: Any = None,
               error: BaseException | None = None) -> None:
        vector = _action_vector(value)
        self._event(
            "executed_action",
            elapsed_s=elapsed_s,
            action_type=(call_kwargs.get("action_type") if "action_type" in call_kwargs
                         else (call_args[1] if len(call_args) > 1 else None)),
            action=vector,
            action_sha256=None if vector is None else digest(vector),
            action_summary=None if vector is not None else summarize(value),
            ok=error is None,
            result_summary=None if error is not None else summarize(result),
            error=None if error is None else {
                "type": type(error).__name__,
                "message": str(error)[:1000],
            },
        )

    def finish(self, *, result: Any = None, error: BaseException | None = None) -> None:
        self.outcome = {
            "official_return_summary": None if error is not None else summarize(result),
            "official_error": None if error is None else {
                "type": type(error).__name__,
                "message": str(error)[:1000],
            },
        }

    def write(self) -> dict[str, Any]:
        body: dict[str, Any] = {
            "protocol": PROTOCOL,
            "adapter_revision": ADAPTER_REVISION,
            "metadata": self.metadata,
            "started_unix_ns": self.started_ns,
            "events": self.events,
            "event_counts": {
                kind: sum(event["kind"] == kind for event in self.events)
                for kind in sorted({event["kind"] for event in self.events})
            },
            "outcome": self.outcome,
        }
        body["trace_sha256"] = digest(body)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(body, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return body


def traced_eval_remote_policy(original, task_name, task_env, args, model_client, st_seed,
                             *, usr_args, test_num=100, video_size=None,
                             instruction_type=None):
    trace_path = usr_args.get("trace_path")
    if not trace_path:
        raise RuntimeError("trace_path must be passed through --additional_info")
    recorder = TraceRecorder(trace_path, {
        "task_name": task_name,
        "task_config": usr_args.get("task_config", "demo_clean"),
        "policy_name": usr_args.get("policy_name"),
        "policy_server": {
            "host": usr_args.get("host"),
            "port": int(usr_args.get("port")),
            "protocol": usr_args.get("protocol"),
        },
        "seed_base": int(st_seed),
        "test_num": int(test_num),
        "instruction_type": instruction_type,
        "action_type": usr_args.get("action_type", "joint"),
        "frequency": usr_args.get("frequency"),
        "device_id": usr_args.get("device_id"),
    })

    original_get_obs = task_env.get_obs
    original_take_action = task_env.take_action
    original_call = model_client.call

    def traced_get_obs(*call_args: Any, **call_kwargs: Any) -> Any:
        started = time.perf_counter()
        try:
            result = original_get_obs(*call_args, **call_kwargs)
        except BaseException:
            recorder.observation({"error": "get_obs_failed"}, elapsed_s=time.perf_counter() - started)
            raise
        recorder.observation(result, elapsed_s=time.perf_counter() - started)
        return result

    def traced_take_action(*call_args: Any, **call_kwargs: Any) -> Any:
        value = call_args[0] if call_args else call_kwargs.get("action")
        started = time.perf_counter()
        try:
            result = original_take_action(*call_args, **call_kwargs)
        except BaseException as exc:
            recorder.action(value, call_args, call_kwargs,
                            elapsed_s=time.perf_counter() - started, error=exc)
            raise
        recorder.action(value, call_args, call_kwargs,
                        elapsed_s=time.perf_counter() - started, result=result)
        return result

    def traced_call(*call_args: Any, **call_kwargs: Any) -> Any:
        name = call_kwargs.get("func_name")
        if name is None and call_args:
            name = call_args[0]
        started = time.perf_counter()
        try:
            result = original_call(*call_args, **call_kwargs)
        except BaseException as exc:
            recorder.rpc(str(name), elapsed_s=time.perf_counter() - started, error=exc)
            raise
        recorder.rpc(str(name), elapsed_s=time.perf_counter() - started, result=result)
        return result

    task_env.get_obs = traced_get_obs
    task_env.take_action = traced_take_action
    model_client.call = traced_call
    try:
        result = original(
            task_name,
            task_env,
            args,
            model_client,
            st_seed,
            usr_args=usr_args,
            test_num=test_num,
            video_size=video_size,
            instruction_type=instruction_type,
        )
        recorder.finish(result=result)
        return result
    except BaseException as exc:
        recorder.finish(error=exc)
        raise
    finally:
        task_env.get_obs = original_get_obs
        task_env.take_action = original_take_action
        model_client.call = original_call
        recorder.write()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--trace-path", required=True)
    known, remainder = parser.parse_known_args(argv)
    root = Path.cwd().resolve()
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    runner = importlib.import_module("scripts.eval_policy_xpolicylab")
    original = runner.eval_remote_policy
    runner.eval_remote_policy = lambda *args, **kwargs: traced_eval_remote_policy(
        original, *args, **kwargs
    )
    old_argv = sys.argv
    try:
        sys.argv = [old_argv[0], *remainder]
        usr_args = runner.parse_args()
        usr_args["trace_path"] = str(Path(known.trace_path).expanduser().resolve())
        runner.main(usr_args)
    finally:
        sys.argv = old_argv
        runner.eval_remote_policy = original
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
