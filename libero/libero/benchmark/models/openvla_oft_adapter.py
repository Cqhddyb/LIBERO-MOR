"""OpenVLA-OFT continuous-action adapter."""

from __future__ import annotations

from typing import Any

from .base import ModelDependencyError, ModelPolicy


class OpenVLAOFTPolicy(ModelPolicy):
    model_id = "openvla_oft"
    model_type = "openvla_oft"
    family = "continuous_vla"
    default_frequency_hz = 20
    image_shape = "2x224x224x3 RGB"

    def __init__(self, **kwargs: Any):
        super().__init__(**kwargs)
        self.name = self.policy_name or "OpenVLA-OFT"

    def _build_backend(self) -> Any:
        if self.checkpoint is None:
            raise ModelDependencyError(
                self.name, "checkpoint is required for OpenVLA-OFT", code="missing_checkpoint"
            )
        from ..vla_adapters import OpenVLAOFTAdapter

        return OpenVLAOFTAdapter(self.checkpoint, **self.adapter_kwargs)


__all__ = ["OpenVLAOFTPolicy"]
