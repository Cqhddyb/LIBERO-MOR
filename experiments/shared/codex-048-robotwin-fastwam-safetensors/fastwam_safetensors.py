"""Auditable FastWAM HuggingFace-safetensors compatibility shim.

The released RoboTwin checkpoint is a LeRobot-style ``model.safetensors`` whose
keys are prefixed with ``model.mot.`` and ``model.proprio_encoder.``. The
XPolicyLab FastWAM loader at the pinned revision expects a torch payload with
``mot`` and (optionally) ``proprio_encoder`` dictionaries. This module performs
only that deterministic prefix conversion; it never changes tensor values or
checkpoint bytes.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

MOT_PREFIX = "model.mot."
PROPRIO_PREFIX = "model.proprio_encoder."
ALLOWED_PREFIXES = (MOT_PREFIX, PROPRIO_PREFIX)


class CheckpointFormatError(ValueError):
    """The checkpoint is not the admitted FastWAM safetensors layout."""


def split_state_dict(state: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Split a HF state dict into FastWAM payload namespaces.

    Returns ``(mot, proprio_encoder, receipt)``. Unknown prefixes, empty MOT
    weights, duplicate post-prefix keys, or non-string keys fail closed.
    """
    if not isinstance(state, Mapping) or not state:
        raise CheckpointFormatError("checkpoint state must be a non-empty mapping")
    mot: dict[str, Any] = {}
    proprio: dict[str, Any] = {}
    unknown: list[str] = []
    for key, value in state.items():
        if not isinstance(key, str):
            raise CheckpointFormatError("checkpoint keys must be strings")
        if key.startswith(MOT_PREFIX):
            stripped = key[len(MOT_PREFIX):]
            if not stripped or stripped in mot:
                raise CheckpointFormatError(f"duplicate/empty MOT key: {key}")
            mot[stripped] = value
        elif key.startswith(PROPRIO_PREFIX):
            stripped = key[len(PROPRIO_PREFIX):]
            if not stripped or stripped in proprio:
                raise CheckpointFormatError(f"duplicate/empty proprio key: {key}")
            proprio[stripped] = value
        else:
            unknown.append(key)
    if unknown:
        raise CheckpointFormatError(
            "unknown checkpoint key prefixes: " + ", ".join(sorted(unknown)[:5])
        )
    if not mot:
        raise CheckpointFormatError("checkpoint has no model.mot weights")
    receipt = {
        "input_format": "huggingface_safetensors",
        "mot_keys": len(mot),
        "proprio_encoder_keys": len(proprio),
        "unknown_keys": 0,
        "prefix_map": {MOT_PREFIX: "mot", PROPRIO_PREFIX: "proprio_encoder"},
    }
    return mot, proprio, receipt


def apply_safetensors_checkpoint(model: Any, path: str | Path) -> dict[str, Any]:
    """Load the admitted safetensors layout into a FastWAM model instance."""
    from safetensors.torch import load_file

    state = load_file(str(Path(path).expanduser().resolve()), device="cpu")
    mot, proprio, receipt = split_state_dict(state)
    missing, unexpected = model.mot.load_state_dict(mot, strict=False)
    if missing or unexpected:
        raise CheckpointFormatError(
            f"MOT state mismatch: missing={list(missing)[:5]}, unexpected={list(unexpected)[:5]}"
        )
    if getattr(model, "proprio_encoder", None) is not None:
        if not proprio:
            raise CheckpointFormatError("model expects proprio_encoder but checkpoint has none")
        p_missing, p_unexpected = model.proprio_encoder.load_state_dict(proprio, strict=False)
        if p_missing or p_unexpected:
            raise CheckpointFormatError(
                "proprio state mismatch: "
                f"missing={list(p_missing)[:5]}, unexpected={list(p_unexpected)[:5]}"
            )
    elif proprio:
        raise CheckpointFormatError("checkpoint has proprio_encoder but model does not")
    receipt.update({"missing": 0, "unexpected": 0, "path": str(Path(path).expanduser().resolve())})
    return receipt


def patch_fastwam_loader() -> None:
    """Patch the pinned XPolicyLab class in an isolated pilot process only."""
    from fastwam.models.wan22.fastwam import FastWAM

    original = FastWAM.load_checkpoint

    def load_checkpoint(self: Any, path: str | Path, optimizer: Any = None) -> dict[str, Any]:
        if not str(path).lower().endswith(".safetensors"):
            return original(self, path, optimizer)
        if optimizer is not None:
            raise CheckpointFormatError("optimizer loading is not supported for inference shim")
        return apply_safetensors_checkpoint(self, path)

    FastWAM.load_checkpoint = load_checkpoint
