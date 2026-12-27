"""Build a score-free ASPIRE host-condition capability matrix.

The matrix joins the canonical full-process registry with the executable Codex
083 host proxy and the Codex 082 bridge admission table. It is an engineering
capability receipt, not a physical RUA result.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys
from typing import Any, Mapping

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
REGISTRY_DIR = ROOT / "experiments/shared/codex-080-full-process-condition-registry"
PROXY_DIR = ROOT / "experiments/shared/codex-083-rua-aspire-host-condition-proxy"
BRIDGE_DIR = ROOT / "experiments/shared/codex-082-rua-roborsibench-aspire-operational-bridge"
for path in (REGISTRY_DIR, PROXY_DIR, BRIDGE_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
import condition_registry  # noqa: E402
import aspire_host_condition_proxy as proxy  # noqa: E402
import aspire_episode_bridge as bridge  # noqa: E402

PROTOCOL = "vla-diag-rua-aspire-full-process-host-capability-matrix-v1"
EXPERIMENT = "codex-087-aspire-full-process-host-conditions"
SCORE_BOUNDARY = {
    "physical_trials": 0,
    "model_scores": 0,
    "official_score_imported": False,
    "native_vla_leaderboard": False,
}
HOST_IMPLEMENTED = {
    "clean", "vision_occlusion", "vision_gaussian_noise", "vision_brightness",
    "vision_compression", "language_paraphrase", "language_ambiguity",
    "language_distractor", "language_typo", "proprio_joint_state_noise",
    "proprio_missing", "execution_action_delay", "execution_action_noise",
    "execution_action_dropout", "output_stale_action",
}
RENDERER_OR_WORLD_BLOCKED = {
    "vision_motion_blur", "vision_defocus_blur", "vision_shadow", "vision_splash",
    "vision_camera_shake", "vision_camera_pose_shift", "proprio_eef_pose_noise",
    "world_object_dynamics", "world_distractor_object", "world_environment_intervention",
    "ood_unseen_object", "output_early_gripper_release",
}


class MatrixError(ValueError):
    pass


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise MatrixError(message)


def digest(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    return sha256(raw).hexdigest()


def _sha(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def build_matrix() -> dict[str, Any]:
    rows = []
    registry_rows = condition_registry.build_conditions()
    registry_by_id = {row["condition_id"]: row for row in registry_rows}
    _need(len(registry_by_id) == 26, "full-process registry must contain 26 perturbation conditions")
    _need((set(HOST_IMPLEMENTED) - {"clean"}) <= set(registry_by_id), "host condition missing from registry")
    _need(set(RENDERER_OR_WORLD_BLOCKED) <= set(registry_by_id), "blocked condition missing from registry")
    rows.append({
        "condition_id": "clean",
        "boundary": "none",
        "registry_status": "reference",
        "host_status": "host_executable_unit_tested",
        "bridge_registered": True,
        "host_executable": True,
        "mechanism": "record_only",
        "condition_hidden_from_policy": False,
        "paired_clean_required": False,
        "execution_note": "Paired clean reference; no perturbation is applied.",
    })
    for condition_id in sorted(registry_by_id):
        registry = registry_by_id[condition_id]
        if condition_id in HOST_IMPLEMENTED:
            status = "host_executable_unit_tested"
            admission = bridge.CONDITION_ADMISSION.get(condition_id)
            if admission is None and condition_id == "execution_action_delay":
                admission = bridge.CONDITION_ADMISSION.get("execution_action_delay")
            _need(admission is not None, f"implemented condition is absent from bridge: {condition_id}")
            mechanism = admission["mechanism"]
            execution_note = "Host API transform is tested; physical score still requires a real ASPIRE run and replay."
        else:
            status = "blocked_until_renderer_or_world_hook"
            mechanism = "not_admitted"
            execution_note = "Do not substitute a named condition for a real renderer/world/exposure receipt."
        rows.append({
            "condition_id": condition_id,
            "boundary": registry["boundary"],
            "registry_status": registry["status"],
            "host_status": status,
            "bridge_registered": condition_id in bridge.CONDITION_ADMISSION,
            "host_executable": condition_id in HOST_IMPLEMENTED,
            "mechanism": mechanism,
            "condition_hidden_from_policy": True,
            "paired_clean_required": True,
            "execution_note": execution_note,
        })
    body: dict[str, Any] = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "status": "score_free_host_capability_audit",
        "conditions": rows,
        "summary": {
            "condition_count": len(rows),
            "perturbation_condition_count": len(rows) - 1,
            "host_executable_unit_tested": sum(row["host_status"] == "host_executable_unit_tested" for row in rows),
            "renderer_or_world_blocked": sum(row["host_status"] == "blocked_until_renderer_or_world_hook" for row in rows),
            "bridge_registered_count": sum(row["bridge_registered"] for row in rows),
            "host_executable_count": sum(row["host_executable"] for row in rows),
        },
        "source_artifacts": [
            {"name": "full_process_registry", "path": str((REGISTRY_DIR / "condition_registry.py").relative_to(ROOT)).replace("\\", "/"), "sha256": _sha(REGISTRY_DIR / "condition_registry.py")},
            {"name": "host_proxy", "path": str((PROXY_DIR / "aspire_host_condition_proxy.py").relative_to(ROOT)).replace("\\", "/"), "sha256": _sha(PROXY_DIR / "aspire_host_condition_proxy.py")},
            {"name": "operational_bridge", "path": str((BRIDGE_DIR / "aspire_episode_bridge.py").relative_to(ROOT)).replace("\\", "/"), "sha256": _sha(BRIDGE_DIR / "aspire_episode_bridge.py")},
        ],
        "score_boundary": dict(SCORE_BOUNDARY),
        "sealed_holdout_touched": False,
        "notes": [
            "Host-executable means the transform and receipt path pass unit tests; it is not a physical RUA score.",
            "proprio_missing uses explicit zero-fill semantics and must be described as such in any paper result.",
            "World interventions, camera extrinsics, blur and OOD remain blocked until their independent host/exposure gates exist.",
        ],
    }
    body["matrix_sha256"] = digest(body)
    return body


def validate_matrix(value: Mapping[str, Any]) -> bool:
    _need(value.get("protocol") == PROTOCOL, "protocol drift")
    _need(value.get("experiment") == EXPERIMENT, "experiment drift")
    _need(value.get("score_boundary") == SCORE_BOUNDARY, "score boundary drift")
    _need(value.get("sealed_holdout_touched") is False, "sealed holdout touched")
    rows = value.get("conditions")
    _need(isinstance(rows, list) and len(rows) == 27, "condition matrix drift")
    _need(value.get("summary", {}).get("condition_count") == 27, "summary drift")
    _need(value.get("summary", {}).get("perturbation_condition_count") == 26, "perturbation summary drift")
    _need(value.get("summary", {}).get("bridge_registered_count") == 15, "bridge registration summary drift")
    _need(value.get("summary", {}).get("host_executable_count") == 15, "host executable summary drift")
    for row in rows:
        _need("bridge_registered" in row and "host_executable" in row, "matrix capability fields missing")
        if row["host_status"] == "blocked_until_renderer_or_world_hook":
            _need(row["host_executable"] is False, f"blocked row marked host executable: {row['condition_id']}")
    _need(value.get("matrix_sha256") == digest({key: val for key, val in value.items() if key != "matrix_sha256"}), "digest drift")
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    value = build_matrix()
    validate_matrix(value)
    out = args.out.expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": value["status"], **value["summary"], "matrix_sha256": value["matrix_sha256"], "out": str(out)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
