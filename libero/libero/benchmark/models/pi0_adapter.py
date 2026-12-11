"""π0 flow-matching policy adapter."""

from __future__ import annotations

from typing import Any

from .base import ModelDependencyError, ModelPolicy


class Pi0Policy(ModelPolicy):
    model_id = "pi0"
    model_type = "pi0"
    family = "flow_matching_vla"
    default_frequency_hz = 20
    image_shape = "2x224x224x3 RGB"

    def __init__(self, **kwargs: Any):
        super().__init__(**kwargs)
        self.name = self.policy_name or "Pi0"

    def _build_backend(self) -> Any:
        if self.checkpoint is None:
            raise ModelDependencyError(
                self.name, "checkpoint is required for Pi0", code="missing_checkpoint"
            )
        from ..vla_adapters import (
            LegacyLeRobotPi0Adapter,
            LeRobotPi0Adapter,
            OpenPIAdapter,
            _lerobot_pi0_checkpoint,
        )

        kwargs = dict(self.adapter_kwargs)
        checkpoint_format = str(kwargs.pop("checkpoint_format", "auto")).lower()
        if checkpoint_format not in {"auto", "lerobot", "openpi"}:
            raise ValueError("checkpoint_format must be one of: auto, lerobot, openpi")
        if checkpoint_format == "lerobot" or (
            checkpoint_format == "auto" and _lerobot_pi0_checkpoint(self.checkpoint)
        ):
            kwargs.pop("config_name", None)
            lerobot_repo_path = kwargs.pop("lerobot_repo_path", kwargs.pop("repo_path", None))
            runtime = str(kwargs.pop("lerobot_runtime", "v044")).lower()
            if runtime in {"legacy", "0.1", "0.1.0"}:
                return LegacyLeRobotPi0Adapter(self.checkpoint, **kwargs)
            if runtime not in {"v044", "0.4", "0.4.4"}:
                raise ValueError(f"unsupported LeRobot pi0 runtime {runtime!r}")
            return LeRobotPi0Adapter(self.checkpoint, repo_path=lerobot_repo_path, **kwargs)
        kwargs.setdefault("config_name", "pi0_libero")
        return OpenPIAdapter(self.checkpoint, **kwargs)


__all__ = ["Pi0Policy"]
