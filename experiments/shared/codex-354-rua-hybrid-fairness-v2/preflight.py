"""CLI preflight for an external RUA benchmark manifest.

The preflight parses a manifest but never imports policy.py, starts services,
loads weights, contacts a simulator, or issues a trial key.  It is therefore a
safe admission step before the existing Codex 351 IPC smoke and Codex 352
physical-pilot execution gate.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping

from rua_benchmark_protocol_v2 import (
    CameraBudgetSpec,
    ContinuousActionSpec,
    ExternalPolicyManifest,
    ProtocolError,
    validate_task_binding,
)


def validate_manifest(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Validate a JSON manifest and return a score-free admission receipt."""
    if not isinstance(payload, Mapping):
        raise ProtocolError("manifest must be a JSON object")
    task_digest = validate_task_binding(payload.get("task", {}))
    action_data = payload.get("action_spec")
    if not isinstance(action_data, Mapping):
        raise ProtocolError("missing action_spec")
    action = ContinuousActionSpec(
        channel_names=tuple(action_data.get("channel_names", ())),
        low=tuple(action_data.get("low", ())),
        high=tuple(action_data.get("high", ())),
        dtype=action_data.get("dtype", ""),
        representation=action_data.get("representation", ""),
    )
    camera_data = payload.get("camera_spec", {})
    if not isinstance(camera_data, Mapping):
        raise ProtocolError("missing camera_spec")
    camera = CameraBudgetSpec(
        mode=camera_data.get("mode", ""),
        max_physical_reads_per_tick=camera_data.get("max_physical_reads_per_tick", 0),
        count_acquisition_in_control_clock=camera_data.get(
            "count_acquisition_in_control_clock", False),
    )
    manifest_data = payload.get("external_policy")
    if not isinstance(manifest_data, Mapping):
        raise ProtocolError("missing external_policy")
    manifest = ExternalPolicyManifest(
        entrypoint=manifest_data.get("entrypoint", ""),
        policy_class=manifest_data.get("policy_class", ""),
        base_class=manifest_data.get("base_class", ""),
        runtime_revision=manifest_data.get("runtime_revision", ""),
        policy_revision=manifest_data.get("policy_revision", ""),
        observation_keys=tuple(manifest_data.get("observation_keys", ())),
        observation_schema_sha256=manifest_data.get("observation_schema_sha256", ""),
        action_schema_sha256=manifest_data.get("action_schema_sha256", ""),
        camera_policy_sha256=manifest_data.get("camera_policy_sha256", ""),
        service_endpoints_sha256=manifest_data.get("service_endpoints_sha256", ""),
        reset_policy=manifest_data.get("reset_policy", ""),
    )
    if manifest.action_schema_sha256 != action.sha256:
        raise ProtocolError("external policy action schema digest mismatch")
    if manifest.camera_policy_sha256 != camera.sha256:
        raise ProtocolError("external policy camera policy digest mismatch")
    max_ticks = payload.get("max_ticks")
    wall_budget_ms = payload.get("wall_budget_ms")
    if type(max_ticks) is not int or max_ticks < 1:
        raise ProtocolError("invalid max_ticks")
    if type(wall_budget_ms) is not int or wall_budget_ms < 1:
        raise ProtocolError("invalid wall_budget_ms")
    return {
        "protocol": "vla-diag-rua-benchmark-v2",
        "status": "admissible_score_free",
        "task_sha256": task_digest,
        "external_policy_sha256": manifest.sha256,
        "action_schema_sha256": action.sha256,
        "camera_policy_sha256": camera.sha256,
        "max_ticks": max_ticks,
        "wall_budget_ms": wall_budget_ms,
        "physical_trials": 0,
        "model_scores": 0,
        "simulation_issued": False,
        "official_score_claimed": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args(argv)
    try:
        payload = json.loads(args.manifest.read_text(encoding="utf-8"))
        receipt = validate_manifest(payload)
    except (OSError, json.JSONDecodeError, ProtocolError) as exc:
        print(json.dumps({"status": "rejected", "reason": str(exc)}, sort_keys=True))
        return 2
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
