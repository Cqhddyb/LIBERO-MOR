"""Model registry, compatibility preflight and provenance utilities."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from . import MODEL_POLICY_CLASSES, canonical_model_id, create_model_policy
from .base import checkpoint_provenance, sha256_path


REGISTRY_SCHEMA_VERSION = "vla-model-registry-v1"
REQUIRED_MODEL_FIELDS = (
    "name", "type", "checkpoint", "observation_adapter", "action_adapter", "language_adapter"
)


def _yaml_load(path: Path) -> dict[str, Any]:
    try:
        import yaml
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("PyYAML is required to read model registry files") from exc
    value = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(value, Mapping):
        raise ValueError(f"model registry must be a mapping: {path}")
    return dict(value)


def load_model_registry(path: str | os.PathLike[str]) -> dict[str, Any]:
    registry_path = Path(path).expanduser().resolve()
    data = _yaml_load(registry_path)
    models = data.get("models")
    if not isinstance(models, Mapping) or not models:
        raise ValueError("model registry requires a non-empty models mapping")
    normalized: dict[str, dict[str, Any]] = {}
    for raw_id, raw_spec in models.items():
        model_id = canonical_model_id(str(raw_id))
        if model_id in normalized:
            raise ValueError(f"duplicate canonical model id in registry: {model_id}")
        if not isinstance(raw_spec, Mapping):
            raise ValueError(f"registry entry {raw_id!r} must be a mapping")
        spec = dict(raw_spec)
        missing = [field for field in REQUIRED_MODEL_FIELDS if field not in spec]
        if missing:
            raise ValueError(f"registry entry {raw_id!r} missing fields: {missing}")
        if str(spec["type"]).lower() not in MODEL_POLICY_CLASSES and model_id not in MODEL_POLICY_CLASSES:
            raise ValueError(f"registry entry {raw_id!r} has unsupported type {spec['type']!r}")
        spec.setdefault("aliases", [])
        spec.setdefault("family", "unknown")
        spec.setdefault("action_dim", 7)
        spec.setdefault("action_range", [-1.0, 1.0])
        spec.setdefault("frequency_hz", 10)
        normalized[model_id] = spec
    return {
        "schema_version": str(data.get("schema_version", REGISTRY_SCHEMA_VERSION)),
        "models": normalized,
    }


def registry_model_spec(registry: Mapping[str, Any], model_id: str) -> dict[str, Any]:
    canonical = canonical_model_id(model_id)
    models = registry.get("models", {})
    if canonical in models:
        return dict(models[canonical])
    for candidate, spec in models.items():
        aliases = {canonical_model_id(candidate), *(canonical_model_id(x) for x in spec.get("aliases", []))}
        if canonical in aliases:
            return dict(spec)
    raise KeyError(f"model {model_id!r} is not present in registry")


def _checkpoint_for_spec(spec: Mapping[str, Any], override: str | None = None) -> str | None:
    value = override if override is not None else spec.get("checkpoint")
    if value is None or str(value).strip() == "":
        return None
    return str(Path(value).expanduser())


def create_registered_policy(
    registry: Mapping[str, Any], model_id: str, *, checkpoint: str | None = None,
    policy_kwargs: Mapping[str, Any] | None = None,
):
    canonical = canonical_model_id(model_id)
    spec = registry_model_spec(registry, canonical)
    kwargs = dict(policy_kwargs or {})
    checkpoint_value = _checkpoint_for_spec(spec, checkpoint)
    if checkpoint_value is not None:
        kwargs.setdefault("checkpoint", checkpoint_value)
    kwargs.setdefault("policy_name", str(spec["name"]))
    if spec.get("adapter_target") and "adapter_target" not in kwargs:
        kwargs["adapter_target"] = spec["adapter_target"]
    return create_model_policy(canonical, **kwargs)


def _dependency_status(spec: Mapping[str, Any]) -> dict[str, Any]:
    dependencies = list(spec.get("dependencies", []))
    missing = [name for name in dependencies if importlib.util.find_spec(str(name)) is None]
    return {
        "required": dependencies,
        "missing": missing,
        "available": not missing,
    }


def compatibility_report(
    registry: Mapping[str, Any], *, registry_path: str | os.PathLike[str] | None = None,
    checkpoint_overrides: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Create an I/O and dependency report without loading checkpoints."""

    overrides = {canonical_model_id(k): v for k, v in (checkpoint_overrides or {}).items()}
    report: dict[str, Any] = {
        "schema_version": "model-compatibility-report-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "registry_path": str(Path(registry_path).resolve()) if registry_path else None,
        "models": {},
    }
    for model_id, raw_spec in sorted(registry.get("models", {}).items()):
        spec = dict(raw_spec)
        checkpoint = _checkpoint_for_spec(spec, overrides.get(model_id))
        dependency = _dependency_status(spec)
        class_type = str(spec.get("type", model_id)).lower()
        policy_class = MODEL_POLICY_CLASSES.get(model_id) or MODEL_POLICY_CLASSES.get(class_type)
        if policy_class is None:
            status = "unsupported_type"
            error = f"no registered policy class for type {class_type!r}"
            static = {}
        else:
            static = policy_class().compatibility()
            error = None
            if checkpoint is None:
                status = "missing_checkpoint"
                error = "checkpoint path is empty"
            elif not Path(checkpoint).expanduser().exists():
                status = "checkpoint_not_found"
                error = f"checkpoint does not exist: {checkpoint}"
            elif not dependency["available"]:
                status = "missing_dependency"
                error = "missing dependencies: " + ", ".join(dependency["missing"])
            elif model_id in {"octo", "cogact", "groot_n1", "univla"} and not spec.get("adapter_target"):
                status = "missing_backend"
                error = "configure adapter_target=module:factory for the upstream API"
            else:
                status = "ready_for_smoke"
        io = {
            "observation": static.get("observation", {
                "images": "RGB HWC camera mapping",
                "image_shape": "HWC RGB (adapter-resized)",
                "language": "UTF-8 instruction string",
                "robot_state": "numeric mapping",
            }),
            "observation_keys": static.get("observation_keys", ["images", "language", "robot_state"]),
            "action_dim": int(spec.get("action_dim", static.get("action_dim", 7))),
            "action_shape": list(spec.get("action_shape", static.get("action_shape", [7]))),
            "action_range": list(spec.get("action_range", static.get("action_range", [-1.0, 1.0]))),
            "frequency_hz": int(spec.get("frequency_hz", static.get("frequency_hz", 10))),
            "frequency": int(spec.get("frequency", static.get("frequency", spec.get("frequency_hz", 10)))),
        }
        report["models"][model_id] = {
            "name": str(spec["name"]),
            "type": class_type,
            "family": str(spec.get("family", static.get("family", "unknown"))),
            "status": status,
            "obs": "compatible" if policy_class is not None else "unsupported",
            "error": error,
            "checkpoint": checkpoint,
            "checkpoint_exists": bool(checkpoint and Path(checkpoint).expanduser().exists()),
            "checkpoint_hash": sha256_path(checkpoint),
            "dependencies": dependency,
            "io": io,
            "adapters": {
                "observation": spec["observation_adapter"],
                "action": spec["action_adapter"],
                "language": spec["language_adapter"],
            },
            "provenance": checkpoint_provenance(
                str(spec["name"]), checkpoint, source=spec.get("source"),
                commit=spec.get("commit"), root=spec.get("source_root"),
            ),
        }
    return report


__all__ = [
    "REGISTRY_SCHEMA_VERSION",
    "REQUIRED_MODEL_FIELDS",
    "compatibility_report",
    "create_registered_policy",
    "load_model_registry",
    "registry_model_spec",
]
