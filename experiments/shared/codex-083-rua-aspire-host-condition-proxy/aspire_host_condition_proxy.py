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
ADAPTER_REVISION = "c083004"
DOC_URL = "https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/policy-library/aspire/"
SUPPORTED_CONDITIONS = frozenset({
    "clean",
    "vision_occlusion",
    "vision_gaussian_noise",
    "vision_brightness",
    "vision_compression",
    "language_paraphrase",
    "language_ambiguity",
    "language_distractor",
    "language_typo",
    "proprio_joint_state_noise",
    "proprio_missing",
    "action_delay",
    "execution_action_delay",
    "execution_action_noise",
    "execution_action_dropout",
    "output_stale_action",
})
ALIASES = {
    "execution_action_delay": "action_delay",
    "world_environment_intervention": "environment_intervention",
}
PROXY_IMPLEMENTED = frozenset({
    "clean",
    "vision_occlusion",
    "vision_gaussian_noise",
    "vision_brightness",
    "vision_compression",
    "language_paraphrase",
    "language_ambiguity",
    "language_distractor",
    "language_typo",
    "proprio_joint_state_noise",
    "proprio_missing",
    "action_delay",
    "execution_action_noise",
    "execution_action_dropout",
    "output_stale_action",
})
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


def _unit_rgb(rgb: Any) -> tuple[Any, Any]:
    _need(np is not None, "vision transforms require numpy")
    array = np.asarray(rgb)
    _need(array.ndim == 3 and array.shape[2] == 3, "camera rgb must have shape (H, W, 3)")
    if np.issubdtype(array.dtype, np.integer):
        return array.astype(np.float64) / 255.0, array.dtype
    _need(np.issubdtype(array.dtype, np.floating), "camera rgb must use an integer or floating dtype")
    return array.astype(np.float64), array.dtype


def _restore_rgb(unit: Any, dtype: Any) -> Any:
    _need(np is not None, "vision transforms require numpy")
    clipped = np.clip(unit, 0.0, 1.0)
    if np.issubdtype(dtype, np.integer):
        return np.rint(clipped * 255.0).astype(dtype)
    return clipped.astype(dtype)


def _transform_rgb(rgb: Any, config: "ConditionConfig", observation_index: int) -> Any:
    unit, dtype = _unit_rgb(rgb)
    condition = config.canonical_condition
    if condition == "vision_gaussian_noise":
        rng = np.random.default_rng(config.seed * 1000003 + observation_index + 17)
        unit = unit + rng.normal(0.0, config.vision_noise_std, size=unit.shape)
    elif condition == "vision_brightness":
        unit = unit * config.brightness_gain
    elif condition == "vision_compression":
        levels = config.compression_levels
        unit = np.rint(unit * (levels - 1)) / (levels - 1)
    return _restore_rgb(unit, dtype)


def _numeric_transform(value: Any, fn: Callable[[Any], Any]) -> Any:
    if np is not None and isinstance(value, np.ndarray):
        return fn(value)
    if isinstance(value, Mapping):
        return {key: _numeric_transform(item, fn) for key, item in value.items()}
    if isinstance(value, tuple):
        return tuple(_numeric_transform(item, fn) for item in value)
    if isinstance(value, list):
        return [_numeric_transform(item, fn) for item in value]
    return value


def _zero_fill(value: Any) -> Any:
    if np is not None and isinstance(value, np.ndarray):
        return np.zeros_like(value)
    if isinstance(value, Mapping):
        return {key: _zero_fill(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return tuple(_zero_fill(item) for item in value)
    if isinstance(value, list):
        return [_zero_fill(item) for item in value]
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return type(value)(0)
    return value


def _add_noise(value: Any, rng: Any, std: float) -> Any:
    if np is not None and isinstance(value, np.ndarray) and np.issubdtype(value.dtype, np.number):
        return value + rng.normal(0.0, std, size=value.shape).astype(value.dtype, copy=False)
    if isinstance(value, Mapping):
        return {key: _add_noise(item, rng, std) for key, item in value.items()}
    if isinstance(value, tuple):
        return tuple(_add_noise(item, rng, std) for item in value)
    if isinstance(value, list):
        return [_add_noise(item, rng, std) for item in value]
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value + float(rng.normal(0.0, std))
    return value


def _action_transform(
    value: Any,
    config: "ConditionConfig",
    action_index: int,
    *,
    recurse_mapping_values: bool = False,
    _rng: Any = None,
) -> Any:
    """Add noise only to documented numeric action targets.

    ASPIRE actions are object-shaped: a ``RobotAction`` can contain an
    ``arms`` mapping whose values are ``ArmCommand`` objects with a numeric
    ``target`` field.  We recurse through registered action containers and
    named ``target`` fields, but deliberately leave gripper values and
    unknown metadata untouched.
    """
    if np is None or config.canonical_condition != "execution_action_noise":
        return value
    rng = _rng if _rng is not None else np.random.default_rng(config.seed * 1000003 + action_index + 101)
    action_fields = {
        "target", "arms", "vector", "action", "left_arm", "right_arm",
        "qpos", "groups", "commands",
    }
    if isinstance(value, np.ndarray) and np.issubdtype(value.dtype, np.number):
        return value + rng.normal(0.0, config.action_noise_std, size=value.shape).astype(value.dtype, copy=False)
    if is_dataclass(value):
        updates: dict[str, Any] = {}
        for field in fields(value):
            if field.name in action_fields:
                updates[field.name] = _action_transform(
                    getattr(value, field.name),
                    config,
                    action_index,
                    recurse_mapping_values=field.name in {"arms", "groups", "commands"},
                    _rng=rng,
                )
        return _copy_with(value, **updates) if updates else value
    if isinstance(value, Mapping):
        transformed: dict[Any, Any] = {}
        for key, item in value.items():
            key_name = str(key)
            if recurse_mapping_values or key_name in action_fields:
                transformed[key] = _action_transform(
                    item,
                    config,
                    action_index,
                    recurse_mapping_values=recurse_mapping_values and key_name not in action_fields
                    or key_name in {"arms", "groups", "commands"},
                    _rng=rng,
                )
            else:
                transformed[key] = item
        return transformed
    if isinstance(value, (list, tuple)):
        if value and all(isinstance(item, (int, float)) and not isinstance(item, bool) for item in value):
            noise = rng.normal(0.0, config.action_noise_std, size=len(value))
            result = [float(item) + float(delta) for item, delta in zip(value, noise, strict=True)]
            return tuple(result) if isinstance(value, tuple) else result
        if recurse_mapping_values:
            transformed = [
                _action_transform(item, config, action_index, recurse_mapping_values=True, _rng=rng)
                for item in value
            ]
            return tuple(transformed) if isinstance(value, tuple) else transformed
    return value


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
    vision_noise_std: float = 0.05
    brightness_gain: float = 0.6
    compression_levels: int = 32
    joint_noise_std: float = 0.02
    action_noise_std: float = 0.01
    action_dropout_every: int = 2
    missing_channels: tuple[str, ...] = ("joint_velocities",)

    @property
    def canonical_condition(self) -> str:
        return ALIASES.get(self.condition_id, self.condition_id)

    def validate(self) -> "ConditionConfig":
        _need(self.condition_id in SUPPORTED_CONDITIONS or self.condition_id in ALIASES,
              f"unsupported host proxy condition: {self.condition_id}")
        _need(type(self.seed) is int and self.seed >= 0, "seed must be non-negative")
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
        language_conditions = {"language_paraphrase", "language_ambiguity", "language_distractor", "language_typo"}
        if self.canonical_condition in language_conditions:
            _need(bool(self.language_override and self.language_override.strip()),
                  f"{self.canonical_condition} requires a non-empty language_override")
        if self.canonical_condition == "action_delay":
            _need(self.action_delay_s > 0.0 or self.stale_action_steps > 0,
                  "action_delay requires a positive delay or stale_action_steps")
        if self.canonical_condition == "output_stale_action":
            _need(self.stale_action_steps > 0,
                  "output_stale_action requires a positive stale_action_steps")
        _need(self.vision_noise_std >= 0.0, "vision_noise_std must be non-negative")
        _need(self.brightness_gain > 0.0, "brightness_gain must be positive")
        _need(isinstance(self.compression_levels, int) and 2 <= self.compression_levels <= 256,
              "compression_levels must be in [2, 256]")
        _need(self.joint_noise_std >= 0.0, "joint_noise_std must be non-negative")
        _need(self.action_noise_std >= 0.0, "action_noise_std must be non-negative")
        _need(isinstance(self.action_dropout_every, int) and self.action_dropout_every >= 1,
              "action_dropout_every must be >= 1")
        _need(bool(self.missing_channels), "missing_channels must be non-empty")
        _need(set(self.missing_channels) <= {"joint_positions", "joint_velocities", "gripper_positions"},
              "missing_channels contains an unsupported RobotState channel")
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
                "vision_gaussian_noise": "camera.rgb.after_decode",
                "vision_brightness": "camera.rgb.before_policy",
                "vision_compression": "camera.rgb.before_policy",
                "language_paraphrase": "instruction.before_policy",
                "language_ambiguity": "instruction.before_policy",
                "language_distractor": "instruction.before_policy",
                "language_typo": "instruction.before_policy",
                "proprio_joint_state_noise": "proprioception.joints.before_policy",
                "proprio_missing": "proprioception.channel.before_policy",
                "action_delay": "action.ack.before_next_observation",
                "execution_action_noise": "action.before_execute",
                "execution_action_dropout": "action.before_execute",
                "output_stale_action": "action.queue.before_execute",
            }[self.config.canonical_condition],
            "condition_parameters": {
                "occlusion_rect": list(self.config.occlusion_rect),
                "occlusion_fill": self.config.occlusion_fill,
                "language_override": self.config.language_override,
                "action_delay_s": self.config.action_delay_s,
                "stale_action_steps": self.config.stale_action_steps,
                "vision_noise_std": self.config.vision_noise_std,
                "brightness_gain": self.config.brightness_gain,
                "compression_levels": self.config.compression_levels,
                "joint_noise_std": self.config.joint_noise_std,
                "action_noise_std": self.config.action_noise_std,
                "action_dropout_every": self.config.action_dropout_every,
                "missing_channels": list(self.config.missing_channels),
            },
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
        return self._owner._read_state(raw, "robot.get_state")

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
        self._last_method: str | None = None
        self._stale_remaining = 0
        self._observation_count = 0
        self._action_count = 0

    @property
    def robot(self) -> Any:
        return _RobotProxy(self._api.robot, self)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._api, name)

    def get_observation(self, *args: Any, **kwargs: Any) -> Any:
        return self._observe(self._api.get_observation(*args, **kwargs), "get_observation")

    def get_robot_state(self, *args: Any, **kwargs: Any) -> Any:
        return self._read_state(self._api.get_robot_state(*args, **kwargs), "get_robot_state")

    def _read_state(self, raw: Any, name: str) -> Any:
        state = self._state(raw)
        self._recorder.record(name, before=raw, after=state)
        return state

    def _observe(self, raw: Any, source: str) -> Any:
        transformed = raw
        condition = self._config.canonical_condition
        if condition == "vision_occlusion":
            transformed = self._occlude_observation(raw)
        elif condition in {"vision_gaussian_noise", "vision_brightness", "vision_compression"}:
            transformed = self._transform_vision(raw)
        elif condition in {"proprio_joint_state_noise", "proprio_missing"}:
            transformed = _copy_with(raw, robot_state=self._state(raw.robot_state))
        elif condition.startswith("language_") and getattr(raw, "task_context", None) is not None:
            transformed = _copy_with(raw, task_context=_copy_with(
                raw.task_context, language=self._config.language_override))
        self._recorder.record("observation", before=raw, after=transformed, details={
            "source": source,
            "observation_index": self._observation_count,
            "canonical_condition": condition,
        })
        self._observation_count += 1
        return transformed

    def get_task_context(self, *args: Any, **kwargs: Any) -> Any:
        raw = self._api.get_task_context(*args, **kwargs)
        transformed = raw
        if self._config.canonical_condition in {
            "language_paraphrase", "language_ambiguity", "language_distractor", "language_typo",
        }:
            transformed = _copy_with(raw, language=self._config.language_override)
        self._recorder.record("task_context", before=raw, after=transformed)
        return transformed

    def action(self, *args: Any, **kwargs: Any) -> Any:
        return self._call_action("action", self._api.action, *args, **kwargs)

    def step(self, *args: Any, **kwargs: Any) -> Any:
        underlying = getattr(self._api, "step", None)
        _need(callable(underlying), "wrapped API does not expose callable step")
        return self._call_action("step", underlying, *args, **kwargs)

    def execute_trajectory(self, *args: Any, **kwargs: Any) -> Any:
        # A batched trajectory is not a single control tick. Never silently
        # bypass an action intervention or perturb a trajectory as one command.
        if self._config.canonical_condition in {"action_delay", "output_stale_action",
                                                "execution_action_noise", "execution_action_dropout"}:
            raise ProxyError("trajectory intervention needs a per-tick simulator hook")
        return self._call_action("execute_trajectory", self._api.execute_trajectory, *args, **kwargs)

    def _call_action(self, name: str, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        before = {"args": args, "kwargs": kwargs}
        forwarded_args = args
        forwarded_kwargs = dict(kwargs)
        condition = self._config.canonical_condition
        self._action_count += 1
        dropped = False
        reused = False
        if condition == "action_delay" and self._config.action_delay_s > 0.0:
            self._sleep(self._config.action_delay_s)
        if condition in {"action_delay", "output_stale_action"} and self._config.stale_action_steps > 0:
            if self._stale_remaining > 0 and self._last_action is not None:
                forwarded_args, forwarded_kwargs = self._last_action
                reused = True
                self._stale_remaining -= 1
            else:
                self._last_action = (args, dict(kwargs))
                self._stale_remaining = self._config.stale_action_steps
        elif condition == "execution_action_noise":
            forwarded_args = tuple(
                _action_transform(value, self._config, self._action_count) for value in args
            )
            forwarded_kwargs = {
                key: _action_transform(value, self._config, self._action_count)
                for key, value in kwargs.items()
            }
        elif condition == "execution_action_dropout":
            if self._action_count % self._config.action_dropout_every == 0 and self._last_action is not None:
                forwarded_args, forwarded_kwargs = self._last_action
                reused = dropped = True
        if reused and self._last_method != name:
            raise ProxyError("cannot hold an action across incompatible API methods")
        forwarded = {"args": forwarded_args, "kwargs": forwarded_kwargs}
        result = fn(*forwarded_args, **forwarded_kwargs)
        self._last_method = name
        self._last_action = (forwarded_args, dict(forwarded_kwargs))
        self._recorder.record(
            name,
            before=before,
            after=forwarded,
            details={
                "delay_s": self._config.action_delay_s,
                "stale_remaining": self._stale_remaining,
                "forwarded_previous_action": reused,
                "dropped": dropped,
                "action_count": self._action_count,
            },
        )
        for field in ("observation", "final_observation"):
            observation = getattr(result, field, None)
            if observation is not None:
                result = _copy_with(result, **{field: self._observe(observation, name + "." + field)})
        return result

    def _transform_vision(self, observation: Any) -> Any:
        cameras = getattr(observation, "cameras", None)
        _need(isinstance(cameras, Mapping) and cameras, "observation has no cameras to transform")
        transformed_cameras: dict[str, Any] = {}
        for name, camera in cameras.items():
            rgb = getattr(camera, "rgb", None)
            _need(rgb is not None, f"camera {name!r} has no rgb field")
            transformed_cameras[name] = _copy_with(
                camera,
                rgb=_transform_rgb(rgb, self._config, self._observation_count),
            )
        return _copy_with(observation, cameras=transformed_cameras)

    def _state(self, state: Any) -> Any:
        if self._config.canonical_condition not in {"proprio_missing", "proprio_joint_state_noise"}:
            return state
        _need(state is not None, "observation has no robot_state for proprioception condition")
        updates: dict[str, Any] = {}
        rng = np.random.default_rng(self._config.seed * 1000003 + self._observation_count + 211) if np is not None else None
        if self._config.canonical_condition == "proprio_joint_state_noise":
            _need(rng is not None, "proprioception noise requires numpy")
            for channel in ("joint_positions", "joint_velocities"):
                updates[channel] = _add_noise(getattr(state, channel), rng, self._config.joint_noise_std)
        else:
            for channel in self._config.missing_channels:
                updates[channel] = _zero_fill(getattr(state, channel))
        return _copy_with(state, **updates)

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
    """Wrap a leaf API or the adapter BEFORE constructing an upstream CapApi."""
    _need(not any(c.__module__ == "cap_harness.api" and c.__name__ == "CapApi" for c in type(api).__mro__),
          "wrap the EnvironmentAdapter before CapApi; composed tools otherwise read pristine inputs")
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
