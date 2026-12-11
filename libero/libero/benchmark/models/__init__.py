"""Unified model adapters for the multimodal LIBERO benchmark."""

from __future__ import annotations

from typing import Any

from .cogact_adapter import CogACTPolicy
from .groot_adapter import GR00TN1Policy, GrootPolicy
from .octo_adapter import OctoPolicy
from .openvla_adapter import OpenVLAPolicy
from .openvla_oft_adapter import OpenVLAOFTPolicy
from .pi05_adapter import Pi05Policy
from .pi0_adapter import Pi0Policy
from .univla_adapter import UniVLAPolicy


MODEL_POLICY_CLASSES = {
    "openvla": OpenVLAPolicy,
    "openvla_oft": OpenVLAOFTPolicy,
    "pi0": Pi0Policy,
    "pi05": Pi05Policy,
    "octo": OctoPolicy,
    "cogact": CogACTPolicy,
    "groot_n1": GR00TN1Policy,
    "univla": UniVLAPolicy,
}

MODEL_ALIASES = {
    "openvla": "openvla",
    "open_vla": "openvla",
    "openvla-oft": "openvla_oft",
    "openvla_oft": "openvla_oft",
    "oft": "openvla_oft",
    "pi0": "pi0",
    "pi0.5": "pi05",
    "pi05": "pi05",
    "pi0_5": "pi05",
    "octo": "octo",
    "cogact": "cogact",
    "groot": "groot_n1",
    "groot-n1": "groot_n1",
    "groot_n1": "groot_n1",
    "gr00t-n1": "groot_n1",
    "gr00t_n1": "groot_n1",
    "univla": "univla",
    "uni_vla": "univla",
}


def canonical_model_id(name: str) -> str:
    key = str(name).strip().lower().replace(" ", "_")
    return MODEL_ALIASES.get(key, key)


def create_model_policy(name: str, **kwargs: Any):
    model_id = canonical_model_id(name)
    policy_class = MODEL_POLICY_CLASSES.get(model_id)
    if policy_class is None:
        raise ValueError(
            f"Unknown registered VLA model {name!r}; available={sorted(MODEL_POLICY_CLASSES)}"
        )
    return policy_class(**kwargs)


__all__ = [
    "CogACTPolicy",
    "GR00TN1Policy",
    "GrootPolicy",
    "OctoPolicy",
    "OpenVLAPolicy",
    "OpenVLAOFTPolicy",
    "Pi0Policy",
    "Pi05Policy",
    "UniVLAPolicy",
    "MODEL_ALIASES",
    "MODEL_POLICY_CLASSES",
    "canonical_model_id",
    "create_model_policy",
]
