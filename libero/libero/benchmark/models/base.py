"""Shared model-policy adapter primitives.

The benchmark only depends on :class:`VLAPolicy`.  This module keeps model
specific imports lazy and makes unsupported upstream checkpoints explicit,
instead of silently substituting a different policy.
"""

from __future__ import annotations

import hashlib
import importlib
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from ..vla_adapters import ModuleVLAAdapter, VLAObservation, make_vla_observation
from ..vla_policy import VLAPolicy


class ModelDependencyError(RuntimeError):
    """Raised when a model adapter cannot be loaded in the current runtime."""

    def __init__(self, model_name: str, reason: str, *, code: str = "dependency_error"):
        self.model_name = str(model_name)
        self.code = str(code)
        self.reason = str(reason)
        super().__init__(f"{self.model_name}: {self.reason}")


def _checkpoint_value(
    checkpoint: str | os.PathLike[str] | None = None,
    *,
    checkpoint_path: str | os.PathLike[str] | None = None,
    model_path: str | os.PathLike[str] | None = None,
) -> str | None:
    value = checkpoint_path or model_path or checkpoint
    if value is None or str(value).strip() == "":
        return None
    # Preserve the caller's path spelling so a POSIX checkpoint can be handed
    # through unchanged to an isolated external adapter on Windows hosts.
    return os.path.expanduser(os.fspath(value))


class ModelPolicy(VLAPolicy):
    """Base class adapting a model-neutral policy to ``VLAPolicy``.

    Subclasses only implement ``_build_backend``.  Backends consume the
    existing ``VLAObservation`` contract; the public benchmark interface keeps
    the explicit raw observation, language and robot-state arguments.
    """

    model_id = "unknown"
    model_type = "unknown"
    family = "unknown"
    default_frequency_hz = 10
    action_dim = 7
    action_range = (-1.0, 1.0)
    image_shape = "HWC RGB (adapter-resized)"

    def __init__(
        self,
        *,
        checkpoint: str | os.PathLike[str] | None = None,
        checkpoint_path: str | os.PathLike[str] | None = None,
        model_path: str | os.PathLike[str] | None = None,
        adapter_target: str | None = None,
        target: str | None = None,
        policy_name: str | None = None,
        **kwargs: Any,
    ):
        self.checkpoint = _checkpoint_value(
            checkpoint, checkpoint_path=checkpoint_path, model_path=model_path
        )
        self.adapter_target = str(adapter_target or target) if (adapter_target or target) else None
        self.policy_name = str(policy_name) if policy_name else None
        self.adapter_kwargs = dict(kwargs)
        self.backend: Any | None = None
        self._load_error: ModelDependencyError | None = None
        self.name = self.policy_name or self.__class__.model_id

    def _build_backend(self) -> Any:
        raise NotImplementedError

    def _build_external_backend(self) -> Any:
        if not self.adapter_target:
            raise ModelDependencyError(
                self.name,
                "no adapter_target was configured; provide module:factory and checkpoint",
                code="missing_backend",
            )
        kwargs = dict(self.adapter_kwargs)
        if self.checkpoint is not None:
            kwargs.setdefault("checkpoint_path", self.checkpoint)
        try:
            return ModuleVLAAdapter(self.adapter_target, **kwargs)
        except (ImportError, ModuleNotFoundError) as exc:
            raise ModelDependencyError(
                self.name, f"external adapter import failed: {exc}", code="missing_dependency"
            ) from exc
        except Exception as exc:
            raise ModelDependencyError(
                self.name, f"external adapter construction failed: {exc}", code="backend_error"
            ) from exc

    def load_checkpoint(self) -> Any:
        """Load the configured checkpoint exactly once and return its backend."""

        if self.backend is not None:
            return self.backend
        if self._load_error is not None:
            raise self._load_error
        try:
            self.backend = self._build_backend()
        except ModelDependencyError as exc:
            self._load_error = exc
            raise
        except (ImportError, ModuleNotFoundError) as exc:
            error = ModelDependencyError(
                self.name, f"required model dependency is unavailable: {exc}",
                code="missing_dependency",
            )
            self._load_error = error
            raise error from exc
        except Exception as exc:
            error = ModelDependencyError(
                self.name, f"checkpoint loading failed: {exc}", code="checkpoint_error"
            )
            self._load_error = error
            raise error from exc
        return self.backend

    def _as_backend_observation(
        self,
        observation: Mapping[str, Any],
        language_instruction: str,
        robot_state: Mapping[str, np.ndarray],
    ) -> VLAObservation:
        combined = dict(observation)
        combined.update(robot_state)
        prepared = make_vla_observation(combined, language_instruction)
        return VLAObservation(
            images=prepared.images,
            proprioception={key: np.asarray(value) for key, value in robot_state.items()},
            language=str(language_instruction),
            raw=combined,
        )

    def reset(self) -> None:
        backend = self.load_checkpoint()
        reset = getattr(backend, "reset", None)
        if callable(reset):
            reset()

    def predict(
        self,
        observation: Mapping[str, Any],
        language_instruction: str,
        robot_state: Mapping[str, np.ndarray],
    ) -> np.ndarray:
        backend = self.load_checkpoint()
        value = backend.predict(
            self._as_backend_observation(observation, language_instruction, robot_state)
        )
        array = np.asarray(value, dtype=np.float32).reshape(-1)
        if array.shape != (self.action_dim,) or not np.all(np.isfinite(array)):
            raise ValueError(
                f"{self.name} returned invalid action shape/values: {array.shape}"
            )
        return np.clip(array, self.action_range[0], self.action_range[1])

    def get_probe_modules(self) -> dict[str, Any] | None:
        if self.backend is None:
            return None
        getter = getattr(self.backend, "get_probe_modules", None)
        return getter() if callable(getter) else None

    @property
    def last_diagnostics(self) -> dict[str, Any]:
        if self.backend is None:
            return {}
        diag = getattr(self.backend, "last_diagnostics", None)
        return dict(diag) if isinstance(diag, Mapping) else {}

    def close(self) -> None:
        if self.backend is not None:
            close = getattr(self.backend, "close", None)
            if callable(close):
                close()
        self.backend = None

    def compatibility(self) -> dict[str, Any]:
        """Return static I/O compatibility metadata without loading weights."""

        return {
            "model_id": self.model_id,
            "name": self.name,
            "type": self.model_type,
            "family": self.family,
            "observation": {
                "images": "RGB HWC camera mapping",
                "image_shape": self.image_shape,
                "language": "UTF-8 instruction string",
                "robot_state": "numeric mapping (model adapter selects fields)",
            },
            "observation_keys": ["images", "language", "robot_state"],
            "action_dim": self.action_dim,
            "action_shape": [self.action_dim],
            "action_range": list(self.action_range),
            "frequency_hz": self.default_frequency_hz,
            "frequency": self.default_frequency_hz,
        }


class ExternalModelPolicy(ModelPolicy):
    """Adapter base for upstream projects with incompatible Python APIs.

    The upstream package is deliberately not imported by the benchmark.  A
    user supplies ``adapter_target=module:factory``; the factory receives the
    checkpoint path and returns an object implementing the model-neutral
    adapter API.  This makes dependency boundaries explicit and reproducible.
    """

    def _build_backend(self) -> Any:
        return self._build_external_backend()


def sha256_path(path: str | os.PathLike[str] | None) -> str | None:
    """Hash a checkpoint file or a directory deterministically."""

    if path is None:
        return None
    target = Path(path).expanduser()
    if not target.exists():
        return None
    digest = hashlib.sha256()
    if target.is_file():
        with target.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        return digest.hexdigest()
    for child in sorted(item for item in target.rglob("*") if item.is_file()):
        relative = child.relative_to(target).as_posix().encode("utf-8")
        digest.update(relative)
        digest.update(b"\0")
        with child.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        digest.update(b"\0")
    return digest.hexdigest()


def git_commit(path: str | os.PathLike[str] | None = None) -> str | None:
    """Resolve the repository commit when available, without network access."""

    cwd = str(Path(path).expanduser()) if path else None
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=cwd, stderr=subprocess.DEVNULL, text=True
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def checkpoint_provenance(
    model_name: str,
    checkpoint_path: str | os.PathLike[str] | None,
    *,
    source: str | None = None,
    commit: str | None = None,
    root: str | os.PathLike[str] | None = None,
) -> dict[str, Any]:
    """Build the immutable provenance record written beside evaluations."""

    resolved = str(Path(checkpoint_path).expanduser().resolve()) if checkpoint_path else None
    return {
        "model_name": str(model_name),
        "checkpoint_path": resolved,
        "checkpoint_hash": sha256_path(resolved),
        "source": source,
        # Do not report the benchmark repository commit as the upstream model
        # commit.  A source root must be explicitly configured before a git
        # revision can be attributed to a model checkpoint.
        "commit": commit if commit is not None else (git_commit(root) if root else None),
        "date": datetime.now(timezone.utc).isoformat(),
    }


__all__ = [
    "ModelDependencyError",
    "ExternalModelPolicy",
    "ModelPolicy",
    "checkpoint_provenance",
    "git_commit",
    "sha256_path",
]
