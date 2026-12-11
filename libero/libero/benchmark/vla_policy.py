"""Unified policy interface for multimodal LIBERO evaluation.

The evaluator passes the raw policy-visible observation, the active language
instruction, and the policy-visible robot state separately.  Model-specific
preprocessing belongs in adapters in this module, never in the environment.
"""

from __future__ import annotations

import abc
import importlib
from collections.abc import Mapping
from typing import Any

import numpy as np

from .vla_adapters import VLAAdapter, VLAObservation, create_adapter, make_vla_observation


class PolicyPredictionFailure(RuntimeError):
    """A valid policy invocation that cannot produce a protocol-compliant action.

    This is distinct from an evaluator or simulator failure.  Real deployment
    models can emit malformed or out-of-vocabulary outputs under perturbation;
    those episodes are robustness failures and must remain in the denominator.
    """


class VLAPolicy(abc.ABC):
    """Model-neutral VLA inference contract used by the benchmark."""

    name = "unnamed"

    @abc.abstractmethod
    def reset(self) -> None:
        """Reset temporal state and queued action chunks for a new episode."""

    @abc.abstractmethod
    def predict(
        self,
        observation: Mapping[str, Any],
        language_instruction: str,
        robot_state: Mapping[str, np.ndarray],
    ) -> np.ndarray:
        """Return one 7-D normalized LIBERO action."""

    def close(self) -> None:
        """Release model resources."""


class MockVLAPolicy(VLAPolicy):
    """Deterministic no-op policy for validating the complete pipeline."""

    name = "mock"

    def reset(self) -> None:
        pass

    def predict(
        self,
        observation: Mapping[str, Any],
        language_instruction: str,
        robot_state: Mapping[str, np.ndarray],
    ) -> np.ndarray:
        del observation, language_instruction, robot_state
        return np.zeros(7, dtype=np.float32)


class RandomVLAPolicy(VLAPolicy):
    """Seeded random policy intended for evaluator integration tests."""

    name = "random"

    def __init__(self, seed: int = 0, scale: float = 0.05):
        self.seed = int(seed)
        self.scale = float(scale)
        self._rng = np.random.default_rng(self.seed)

    def reset(self) -> None:
        # A clean/perturbed pair receives the same random action stream.
        self._rng = np.random.default_rng(self.seed)

    def predict(
        self,
        observation: Mapping[str, Any],
        language_instruction: str,
        robot_state: Mapping[str, np.ndarray],
    ) -> np.ndarray:
        del observation, language_instruction, robot_state
        return np.clip(self._rng.normal(0.0, self.scale, 7), -1.0, 1.0).astype(np.float32)


class AdapterVLAPolicy(VLAPolicy):
    """Expose an existing model adapter through the strict three-input API."""

    def __init__(self, adapter: VLAAdapter):
        self.adapter = adapter
        self.name = adapter.name

    def reset(self) -> None:
        self.adapter.reset()

    def predict(
        self,
        observation: Mapping[str, Any],
        language_instruction: str,
        robot_state: Mapping[str, np.ndarray],
    ) -> np.ndarray:
        # Keep images and other raw fields intact while making the explicit
        # robot_state argument authoritative for model adapters.
        combined_observation = dict(observation)
        combined_observation.update(robot_state)
        prepared = make_vla_observation(combined_observation, language_instruction)
        prepared = VLAObservation(
            images=prepared.images,
            proprioception={key: np.asarray(value) for key, value in robot_state.items()},
            language=str(language_instruction),
            raw=combined_observation,
        )
        return self.adapter.predict(prepared)

    def close(self) -> None:
        self.adapter.close()


class ExternalCheckpointPolicy(VLAPolicy):
    """Load a project policy factory without assuming its checkpoint format.

    ``target`` is ``module:factory``. The factory receives ``checkpoint_path``
    plus ``policy_kwargs`` and must return an object implementing the public
    :class:`VLAPolicy` signature (or a callable with that same signature).
    """

    def __init__(
        self,
        target: str,
        *,
        checkpoint_path: str | None = None,
        policy_name: str | None = None,
        **policy_kwargs: Any,
    ):
        if ":" not in target:
            raise ValueError("external policy target must be written as module:factory")
        module_name, attribute_name = target.split(":", 1)
        factory = getattr(importlib.import_module(module_name), attribute_name)
        factory_kwargs = dict(policy_kwargs)
        if checkpoint_path is not None:
            factory_kwargs.setdefault("checkpoint_path", checkpoint_path)
        self.policy = factory(**factory_kwargs) if callable(factory) else factory
        self.name = policy_name or getattr(self.policy, "name", target)

    def reset(self) -> None:
        reset = getattr(self.policy, "reset", None)
        if reset is not None:
            reset()

    def predict(
        self,
        observation: Mapping[str, Any],
        language_instruction: str,
        robot_state: Mapping[str, np.ndarray],
    ) -> np.ndarray:
        predict = getattr(self.policy, "predict", None)
        if predict is None and callable(self.policy):
            predict = self.policy
        if predict is None:
            raise TypeError("external policy must implement predict(...) or __call__(...)")
        return predict(observation, language_instruction, robot_state)

    def close(self) -> None:
        close = getattr(self.policy, "close", None)
        if close is not None:
            close()


def create_policy(name: str, **kwargs: Any) -> VLAPolicy:
    """Construct a unified policy by stable evaluator name."""

    key = str(name).lower()
    if key in {"mock", "zero", "noop", "dummy"}:
        return MockVLAPolicy()
    if key == "random":
        return RandomVLAPolicy(
            seed=int(kwargs.pop("seed", 0)),
            scale=float(kwargs.pop("scale", 0.05)),
        )
    if key in {"external", "checkpoint"}:
        target = kwargs.pop("target", None)
        if not target:
            raise ValueError("external policy needs target=module:factory")
        return ExternalCheckpointPolicy(str(target), **kwargs)
    if ":" in name:
        return ExternalCheckpointPolicy(name, **kwargs)
    # The model registry owns all model-specific adapters.  Importing it here
    # keeps the lightweight mock/random policies usable without importing any
    # upstream VLA repository or checkpoint code.
    from .models import MODEL_POLICY_CLASSES, canonical_model_id, create_model_policy

    registered_id = canonical_model_id(name)
    if registered_id in MODEL_POLICY_CLASSES:
        return create_model_policy(registered_id, **kwargs)
    if key in {
        "openvla_generic",
        "openpi",
        "pi0_libero",
        "pi05_libero",
    }:
        return AdapterVLAPolicy(create_adapter(name, **kwargs))
    raise ValueError(
        f"Unknown VLA policy {name!r}. Use mock, random, pi05, openvla, "
        "openvla_oft, external, or module:factory."
    )


__all__ = [
    "PolicyPredictionFailure",
    "VLAPolicy",
    "MockVLAPolicy",
    "RandomVLAPolicy",
    "AdapterVLAPolicy",
    "ExternalCheckpointPolicy",
    "create_policy",
]
