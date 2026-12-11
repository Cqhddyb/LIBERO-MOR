"""OpenVLA model adapter."""

from __future__ import annotations

from typing import Any

from .base import ModelDependencyError, ModelPolicy


class OpenVLAPolicy(ModelPolicy):
    model_id = "openvla"
    model_type = "openvla"
    family = "token_vla"
    default_frequency_hz = 5
    image_shape = "224x224x3 RGB"

    def __init__(self, **kwargs: Any):
        super().__init__(**kwargs)
        self.name = self.policy_name or "OpenVLA"

    def _build_backend(self) -> Any:
        if self.checkpoint is None:
            raise ModelDependencyError(
                self.name, "checkpoint is required for OpenVLA", code="missing_checkpoint"
            )
        from ..vla_adapters import OpenVLAAdapter

        return OpenVLAAdapter(self.checkpoint, **self.adapter_kwargs)


__all__ = ["OpenVLAPolicy"]
