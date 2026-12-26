"""Host-owned ASPIRE condition proxy for the first real RUA pilot.

The proxy is deliberately independent of the private RoboRSIBench checkout.  It
wraps the public object-shaped API exposed to a Worker and applies only a
pre-registered host condition.  The policy receives transformed observations or
actions, never the condition label.  A sidecar recorder emits a condition
receipt and event log for the VLA-Diag evidence gate.

This module is a host integration component, not a scorer.  It does not import
``done()``, inspect an official score, or decide strict/strict20/relaxed/weak
success.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, fields, is_dataclass, replace
from hashlib import sha256
import json
from pathlib import Path
import time
from typing import Any, Callable, Mapping, Sequence

try:
    import numpy as np
except ImportError:  # pragma: no cover - the runtime dependency is declared by the benchmark
    np = None  # type: ignore[assignment]

PROTOCOL = "vla-diag-rua-roborsibench-aspire-host-condition-proxy-v1"
EXPERIMENT = "codex-083-rua-aspire-host-condition-proxy"
ADAPTER_REVISION = "c083001"
DOC_URL = "https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/policy-library/aspire/"
SUPPORTED_CONDITIONS = frozenset({
    "clean",
    "vision_occlusion",
    "language_paraphrase",
    "action_delay",
    "execution_action_delay",
})
ALIASES = {
    "execution_action_delay": "action_delay",
    "proprio_missing": "proprio_dropout",
    "world_environment_intervention": "environment_intervention",
}
PROXY_IMPLEMENTED = frozenset({"clean", "vision_occlusion", "language_paraphrase", "action_delay"})
SCORE_BOUNDARY = {
    "physical_trials": 0,
    "model_scores": 0,
    "official_score_imported": False,
    "native_vla_leaderboard": False,
}


class ProxyError(ValueError):
    """Raised when a host condition cannot be applied safely."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise ProxyError(message)


def _canonical(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def digest(value: Any) -> str:
    raw = value if isinstance(value, bytes) else _canonical(value)
    return sha256(raw).hexdigest()


def _array_digest(value: Any) -> str:
    if np is None or not isinstance(value, np.ndarray):
        return digest(repr(value))
    header = _canonical({"dtype": str(value.dtype), "shape": list(value.shape)})
    return digest(header + value.tobytes(order="C"))


def _object_digest(value: Any) -> str:
    if np is not None and isinstance(value, np.ndarray):
        return _array_digest(value)
    if isinstance(value, Mapping):
        return digest({str(key): _object_digest(item) for key, item in sorted(value.items(), key=lambda row: str(row[0]))})
    if is_dataclass(value):
        return digest({field.name: _object_digest(getattr(value, field.name)) for field in fields(value)})
    if isinstance(value, (list, tuple)):
        return digest([_object_digest(item) for item in value])
    if isinstance(value, (str, int, float, bool)) or value is None:
        return digest(value)
    return digest(repr(value))


def _copy_with(value: Any, **updates: Any) -> Any:
    """Replace a dataclass or copy an object without importing ASPIRE types."""
    if is_dataclass(value):
        return replace(value, **updates)
    try:
        clone = value.__class__.__new__(value.__class__)
        if hasattr(value, "__dict__"):
            clone.__dict__.update(value.__dict__)
            for key, item in updates.items():
                setattr(clone, key, item)
            return clone
    except Exception as exc:  # pragma: no cover - defensive fallback
        raise ProxyError(f"cannot copy API object of type {type(value).__name__}: {exc}") from exc
    raise ProxyError(f"API object of type {type(value).__name__} is not replaceable")


def _mask_rgb(rgb: Any, rect: tuple[float, float, float, float], fill_value: float) -> Any:
    _need(np is not None, "vision_occlusion requires numpy")
    array = np.asarray(rgb)
    _need(array.ndim == 3 and array.shape[2] == 3, "camera rgb must have shape (H, W, 3)")
    _need(all(0.0 <= value <= 1.0 for value in rect), "occlusion rect must be normalized")
    x0, y0, x1, y1 = rect
    _need(x0 < x1 and y0 < y1, "occlusion rect must have positive area")
    height, width = array.shape[:2]
    left = max(0, min(width - 1, int(round(x0 * width))))
    top = max(0, min(height - 1, int(round(y0 * height))))
    right = max(left + 1, min(width, int(round(x1 * width))))
    bottom = max(top + 1, min(height, int(round(y1 * height))))
    result = np.array(array, copy=True)
    if np.issubdtype(result.dtype, np.integer):
        value = int(round(fill_value * 255.0))
    else:
        value = float(fill_value)
    result[top:bottom, left:right, :] = value
    return result


@dataclass(frozen=True)
class ConditionConfig:
    """A host-only condition; no field is exposed through the wrapped API."""

    condition_id: str
    seed: int
    paired_clean_id: str
    hidden_from_policy: bool = True
    occlusion_rect: tuple[float, float, float, float] = (0.25, 0.25, 0.75, 0.75)
    occlusion_fill: float = 0.0
    language_override: str | None = None
    action_delay_s: float = 0.0
    stale_action_steps: int = 0

    @property
    def canonical_condition(self) -> str:
        return ALIASES.get(self.condition_id, self.condition_id)

    def validate(self) -> "ConditionConfig":
        _need(self.condition_id in SUPPORTED_CONDITIONS or self.condition_id in ALIASES,
              f"unsupported host proxy condition: {self.condition_id}")
        _need(isinstance(self.seed, int) and self.seed >= 0, "seed must be non-negative")
        _need(bool(self.paired_clean_id.strip()), "paired_clean_id must be non-empty")
        _need(self.condition_id == "clean" or self.hidden_from_policy is True,
              "non-clean condition labels must be hidden from policy")
        _need(all(0.0 <= value <= 1.0 for value in self.occlusion_rect), "invalid occlusion rect")
        _need(self.occlusion_rect[0] < self.occlusion_rect[2], "occlusion rect x interval is empty")
        _need(self.occlusion_rect[1] < self.occlusion_rect[3], "occlusion rect y interval is empty")
        _need(0.0 <= self.occlusion_fill <= 1.0, "occlusion_fill must be in [0, 1]")
        _need(self.action_delay_s >= 0.0, "action_delay_s must be non-negative")
        _need(isinstance(self.stale_action_steps, int) and self.stale_action_steps >= 0,
              "stale_action_steps must be non-negative")
        if self.canonical_condition == "language_paraphrase":
            _need(bool(self.language_override and self.language_override.strip()),
                  "language_paraphrase requires a non-empty language_override")
        if self.canonical_condition == "action_delay":
            _need(self.action_delay_s > 0.0 or self.stale_action_steps > 0,
                  "action_delay requires a positive delay or stale_action_steps")
        _need(self.canonical_condition in PROXY_IMPLEMENTED,
              f"condition {self.condition_id} has no implemented proxy hook yet")
        return self


class ConditionRecorder:
    """Collect host-side events and write a hash-bound receipt."""

    def __init__(
        self,
        config: ConditionConfig,
        *,
        clock: Callable[[], float] = time.monotonic,
        receipt_dir: Path | None = None,
    ) -> None:
        self.config = config.validate()
        self._clock = clock
        self.receipt_dir = receipt_dir.expanduser().resolve() if receipt_dir is not None else None
        self.events: list[dict[str, Any]] = []
        self._started = clock()

    def record(self, event: str, *, before: Any = None, after: Any = None, details: Mapping[str, Any] | None = None) -> None:
        row: dict[str, Any] = {
            "event_index": len(self.events),
            "event": event,
            "wall_monotonic_s": round(self._clock() - self._started, 9),
            "before_sha256": _object_digest(before) if before is not None else None,
            "after_sha256": _object_digest(after) if after is not None else None,
            "details": dict(details or {}),
        }
        self.events.append(row)

    def build_receipt(self, *, event_path: str | None = None) -> dict[str, Any]:
        body = {
            "protocol": PROTOCOL,
            "experiment": EXPERIMENT,
            "adapter_revision": ADAPTER_REVISION,
            "documentation": DOC_URL,
            "condition_id": self.config.condition_id,
            "canonical_condition": self.config.canonical_condition,
            "seed": self.config.seed,
            "paired_clean_id": self.config.paired_clean_id,
            "condition_hidden_from_policy": self.config.hidden_from_policy,
            "injection_hook": {
                "clean": None,
                "vision_occlusion": "camera.rgb.before_policy",
                "language_paraphrase": "instruction.before_policy",
                "action_delay": "action.ack.before_next_observation",
            }[self.config.canonical_condition],
            "event_count": len(self.events),
            "event_log": event_path,
            "events_sha256": digest(self.events),
            "score_boundary": dict(SCORE_BOUNDARY),
            "official_score_imported": False,
            "sealed_holdout_touched": False,
        }
        body["receipt_sha256"] = digest(body)
        return body

    def write(self, directory: Path | None = None) -> tuple[Path, Path]:
        directory = directory or self.receipt_dir
        _need(directory is not None, "receipt directory is required")
        directory = directory.expanduser().resolve()
        directory.mkdir(parents=True, exist_ok=True)
        events_path = directory / "condition-events.json"
        receipt_path = directory / "host-condition-receipt.json"
        events_path.write_text(json.dumps(self.events, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        receipt = self.build_receipt(event_path=events_path.name)
        receipt_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return receipt_path, events_path


class _RobotProxy:
    """Proxy the documented nested robot surface without exposing the condition."""

    def __init__(self, robot: Any, owner: "AspireConditionProxy") -> None:
        self._robot = robot
        self._owner = owner

    def __getattr__(self, name: str) -> Any:
        return getattr(self._robot, name)

    def get_state(self, *args: Any, **kwargs: Any) -> Any:
        raw = self._robot.get_state(*args, **kwargs)
        self._owner._recorder.record("robot.get_state", before=raw, after=raw)
        return raw

    def move_joints(self, *args: Any, **kwargs: Any) -> Any:
        return self._owner._call_action(
            "robot.move_joints", self._robot.move_joints, *args, **kwargs
        )


class AspireConditionProxy:
    """Transparent API proxy that hides and applies one host condition."""

    def __init__(
        self,
        api: Any,
        config: ConditionConfig,
        recorder: ConditionRecorder,
        *,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._api = api
        self._config = config.validate()
        self._recorder = recorder
        self._sleep = sleep
        self._last_action: Any = None
        self._stale_remaining = 0

    @property
    def robot(self) -> Any:
        return _RobotProxy(self._api.robot, self)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._api, name)

    def get_observation(self, *args: Any, **kwargs: Any) -> Any:
        raw = self._api.get_observation(*args, **kwargs)
        transformed = raw
        if self._config.canonical_condition == "vision_occlusion":
            transformed = self._occlude_observation(raw)
        self._recorder.record("observation", before=raw, after=transformed)
        return transformed

    def get_task_context(self, *args: Any, **kwargs: Any) -> Any:
        raw = self._api.get_task_context(*args, **kwargs)
        transformed = raw
        if self._config.canonical_condition == "language_paraphrase":
            transformed = _copy_with(raw, language=self._config.language_override)
        self._recorder.record("task_context", before=raw, after=transformed)
        return transformed

    def action(self, *args: Any, **kwargs: Any) -> Any:
        return self._call_action("action", self._api.action, *args, **kwargs)

    def step(self, *args: Any, **kwargs: Any) -> Any:
        underlying = getattr(self._api, "step", None)
        _need(callable(underlying), "wrapped API does not expose callable step")
        return self._call_action("step", underlying, *args, **kwargs)

    def _call_action(self, name: str, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        before = {"args": args, "kwargs": kwargs}
        forwarded_args = args
        forwarded_kwargs = dict(kwargs)
        if self._config.canonical_condition == "action_delay" and self._config.action_delay_s > 0.0:
            self._sleep(self._config.action_delay_s)
        if self._config.canonical_condition == "action_delay" and self._config.stale_action_steps > 0:
            if self._stale_remaining > 0 and self._last_action is not None:
                forwarded_args, forwarded_kwargs = self._last_action
                self._stale_remaining -= 1
            else:
                self._last_action = (args, dict(kwargs))
                self._stale_remaining = self._config.stale_action_steps
        result = fn(*forwarded_args, **forwarded_kwargs)
        self._recorder.record(
            name,
            before=before,
            after=result,
            details={
                "delay_s": self._config.action_delay_s,
                "stale_remaining": self._stale_remaining,
                "forwarded_previous_action": forwarded_args is not args or forwarded_kwargs is not kwargs,
            },
        )
        return result

    def _occlude_observation(self, observation: Any) -> Any:
        cameras = getattr(observation, "cameras", None)
        _need(isinstance(cameras, Mapping) and cameras, "observation has no cameras to occlude")
        transformed_cameras: dict[str, Any] = {}
        for name, camera in cameras.items():
            rgb = getattr(camera, "rgb", None)
            _need(rgb is not None, f"camera {name!r} has no rgb field")
            transformed_cameras[name] = _copy_with(
                camera,
                rgb=_mask_rgb(rgb, self._config.occlusion_rect, self._config.occlusion_fill),
            )
        return _copy_with(observation, cameras=transformed_cameras)


def wrap_api(api: Any, config: ConditionConfig, receipt_dir: Path) -> tuple[AspireConditionProxy, ConditionRecorder]:
    """Wrap an ASPIRE API instance and create its host-side recorder."""
    recorder = ConditionRecorder(config, receipt_dir=receipt_dir)
    return AspireConditionProxy(api, config, recorder), recorder


def validate_receipt(receipt: Mapping[str, Any]) -> bool:
    _need(receipt.get("protocol") == PROTOCOL, "condition proxy protocol drift")
    _need(receipt.get("experiment") == EXPERIMENT, "condition proxy experiment drift")
    _need(receipt.get("score_boundary") == SCORE_BOUNDARY, "score boundary drift")
    _need(receipt.get("official_score_imported") is False, "official score import is forbidden")
    _need(receipt.get("sealed_holdout_touched") is False, "sealed holdout touched")
    observed = receipt.get("receipt_sha256")
    _need(isinstance(observed, str), "receipt_sha256 missing")
    expected = digest({key: value for key, value in receipt.items() if key != "receipt_sha256"})
    _need(observed == expected, "condition receipt digest drift")
    return True


def _write_demo_receipt(args: argparse.Namespace) -> int:
    config = ConditionConfig(
        condition_id=args.condition_id,
        seed=args.seed,
        paired_clean_id=args.paired_clean_id,
        hidden_from_policy=args.condition_id != "clean",
        occlusion_rect=tuple(args.occlusion_rect),
        occlusion_fill=args.occlusion_fill,
        language_override=args.language_override,
        action_delay_s=args.action_delay_s,
        stale_action_steps=args.stale_action_steps,
    )
    recorder = ConditionRecorder(config)
    receipt_path, events_path = recorder.write(args.out_dir)
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    validate_receipt(receipt)
    print(json.dumps({"status": "receipt_written", "receipt": str(receipt_path), "events": str(events_path)}, sort_keys=True))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--condition-id", choices=sorted(SUPPORTED_CONDITIONS), required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--paired-clean-id", required=True)
    parser.add_argument("--occlusion-rect", nargs=4, type=float, default=(0.25, 0.25, 0.75, 0.75))
    parser.add_argument("--occlusion-fill", type=float, default=0.0)
    parser.add_argument("--language-override")
    parser.add_argument("--action-delay-s", type=float, default=0.0)
    parser.add_argument("--stale-action-steps", type=int, default=0)
    args = parser.parse_args(argv)
    return _write_demo_receipt(args)


if __name__ == "__main__":
    raise SystemExit(main())
