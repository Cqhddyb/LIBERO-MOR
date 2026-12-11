"""π0.5 flow-matching policy adapter."""

from __future__ import annotations

from typing import Any

from .base import ModelDependencyError, ModelPolicy


class Pi05Policy(ModelPolicy):
    model_id = "pi05"
    model_type = "pi05"
    family = "flow_matching_vla"
    default_frequency_hz = 20
    image_shape = "2x224x224x3 RGB"

    def __init__(self, **kwargs: Any):
        super().__init__(**kwargs)
        self.name = self.policy_name or "Pi0.5"

    def _build_backend(self) -> Any:
        if self.checkpoint is None:
            raise ModelDependencyError(
                self.name, "checkpoint is required for Pi0.5", code="missing_checkpoint"
            )
        from ..vla_adapters import OpenPIAdapter

        kwargs = dict(self.adapter_kwargs)
        kwargs.setdefault("config_name", "pi05_libero")
        return OpenPIAdapter(self.checkpoint, **kwargs)


__all__ = ["Pi05Policy"]
