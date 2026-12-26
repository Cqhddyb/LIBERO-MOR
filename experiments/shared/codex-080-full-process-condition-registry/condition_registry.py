"""Canonical full-process perturbation registry for VLA-Diag.

This registry unifies the perturbation vocabulary used by the native LIBERO
suite, the language extension, and the RoboRSIBench/RUA adapter.  It is a
contract for paired, hidden, auditable conditions; it is not a score table and
does not change the frozen experiment plan or any denominator.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PROTOCOL = "vla-diag-full-process-condition-registry-v1"
EXPERIMENT = "codex-080-full-process-condition-registry"
BOUNDARIES = ("observation", "language", "proprioception", "execution", "world", "action_output")
SEVERITIES = ("S0", "S1", "S2", "S3")
STATUS = ("contract_specified", "extension_planned")
SCORE_BOUNDARY = {
    "physical_trials": 0,
    "model_scores": 0,
    "official_score_imported": False,
    "native_vla_leaderboard": False,
}

SOURCE_FILES = {
    "native_manifest": ROOT / "benchmark_manifest.json",
    "language_manifest": ROOT / "experiments/shared/codex-059-language-generalization-suite/manifest_language_generalization_v1.json",
    "rua_condition_profile": ROOT / "experiments/shared/codex-067-rua-aspire-condition-profile/aspire_condition_profile.py",
    "full_process_card": ROOT / "experiments/shared/codex-041-full-process-diagnostic-card/full_process_card.py",
}


def _sha(path: Path) -> str:
    h = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def digest(value: Any) -> str:
    return sha256(_canonical(value)).hexdigest()


class RegistryError(ValueError):
    """Raised when a condition is unsafe, unpaired, or under-specified."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise RegistryError(message)


def _condition(condition_id: str, *, boundary: str, family: str,
               source_names: Sequence[str], hook: str,
               score_fields: Sequence[str], status: str = "contract_specified",
               ood: bool = False, notes: str = "") -> dict[str, Any]:
    _need(boundary in BOUNDARIES, f"invalid boundary: {boundary}")
    _need(status in STATUS, f"invalid status: {status}")
    _need(bool(source_names), f"{condition_id}: source_names required")
    return {
        "condition_id": condition_id,
        "boundary": boundary,
        "family": family,
        "source_names": list(source_names),
        "injection_hook": hook,
        "severity_levels": list(SEVERITIES),
        "paired_clean_required": True,
        "condition_hidden_from_policy": True,
        "ood": ood,
        "status": status,
        "score_fields": list(score_fields),
        "required_receipts": [
            "condition_receipt_sha256",
            "trajectory_sha256",
            "checker_sha256",
            "manifest_sha256",
            "replay_sha256",
        ],
        "notes": notes,
    }


def build_conditions() -> list[dict[str, Any]]:
    outcomes = ("strict", "strict20", "relaxed", "weak_success", "process_events")
    timing_outcomes = outcomes + ("wall_s", "sim_s", "policy_wait_s", "p50_latency_ms", "p95_latency_ms", "rtf")
    return [
        _condition("vision_gaussian_noise", boundary="observation", family="vision", source_names=["gaussian_noise"], hook="camera.rgb.after_decode", score_fields=outcomes),
        _condition("vision_motion_blur", boundary="observation", family="vision", source_names=["motion_blur"], hook="camera.rgb.before_policy", score_fields=outcomes),
        _condition("vision_defocus_blur", boundary="observation", family="vision", source_names=["defocus_blur"], hook="camera.rgb.before_policy", score_fields=outcomes),
        _condition("vision_compression", boundary="observation", family="vision", source_names=["compression"], hook="camera.rgb.before_policy", score_fields=outcomes),
        _condition("vision_brightness", boundary="observation", family="vision", source_names=["brightness"], hook="camera.rgb.before_policy", score_fields=outcomes),
        _condition("vision_shadow", boundary="observation", family="vision", source_names=["shadow"], hook="camera.rgb.before_policy", score_fields=outcomes),
        _condition("vision_splash", boundary="observation", family="vision", source_names=["splash"], hook="camera.rgb.before_policy", score_fields=outcomes),
        _condition("vision_occlusion", boundary="observation", family="vision", source_names=["occlusion"], hook="camera.rgb.before_policy", score_fields=outcomes),
        _condition("vision_camera_shake", boundary="observation", family="vision", source_names=["camera_shake"], hook="camera.extrinsics.before_render", score_fields=outcomes),
        _condition("vision_camera_pose_shift", boundary="observation", family="vision", source_names=["camera_pose_shift"], hook="camera.extrinsics.before_render", score_fields=outcomes),
        _condition("language_paraphrase", boundary="language", family="language_grounding", source_names=["paraphrase", "lexical_paraphrase"], hook="instruction.before_policy", score_fields=outcomes),
        _condition("language_ambiguity", boundary="language", family="language_grounding", source_names=["ambiguous_instruction", "referent_ambiguity"], hook="instruction.before_policy", score_fields=outcomes, notes="A lucky fixed-slot action is not enough; semantic referent must be checked."),
        _condition("language_distractor", boundary="language", family="language_grounding", source_names=["distractor_instruction"], hook="instruction.before_policy", score_fields=outcomes),
        _condition("language_typo", boundary="language", family="language_grounding", source_names=["typo"], hook="instruction.before_policy", score_fields=outcomes),
        _condition("proprio_joint_state_noise", boundary="proprioception", family="proprioception", source_names=["joint_state_noise"], hook="proprioception.joints.before_policy", score_fields=outcomes),
        _condition("proprio_eef_pose_noise", boundary="proprioception", family="proprioception", source_names=["eef_pose_noise"], hook="proprioception.eef.before_policy", score_fields=outcomes),
        _condition("proprio_missing", boundary="proprioception", family="proprioception", source_names=["missing_proprioception", "proprio_dropout_zero"], hook="proprioception.channel.before_policy", score_fields=outcomes, notes="NC is allowed only when Gate 0.3 proves the channel is not consumed."),
        _condition("execution_action_noise", boundary="execution", family="execution", source_names=["action_execution_noise"], hook="action.before_execute", score_fields=timing_outcomes),
        _condition("execution_action_delay", boundary="execution", family="execution", source_names=["action_delay"], hook="action.ack.before_next_observation", score_fields=timing_outcomes),
        _condition("execution_action_dropout", boundary="execution", family="execution", source_names=["action_dropout"], hook="action.before_execute", score_fields=timing_outcomes),
        _condition("world_object_dynamics", boundary="world", family="world_intervention", source_names=["object_dynamics"], hook="world.object.pose_mid_episode", score_fields=outcomes),
        _condition("world_distractor_object", boundary="world", family="world_intervention", source_names=["distractor_object"], hook="world.scene.before_reset", score_fields=outcomes),
        _condition("world_environment_intervention", boundary="world", family="world_intervention", source_names=["environment_intervention"], hook="world.object.pose_mid_episode", score_fields=outcomes, status="extension_planned"),
        _condition("ood_unseen_object", boundary="world", family="ood_generalization", source_names=["unseen_object_name", "ood_unseen_object"], hook="world.object.identity_before_reset", score_fields=outcomes, status="extension_planned", ood=True, notes="Requires an explicit exposure manifest proving the object is held out."),
        _condition("output_early_gripper_release", boundary="action_output", family="output_perturbation", source_names=["early_gripper_release"], hook="action.gripper.after_policy_before_execute", score_fields=outcomes, status="extension_planned"),
        _condition("output_stale_action", boundary="action_output", family="output_perturbation", source_names=["stale_action"], hook="action.queue.before_execute", score_fields=timing_outcomes, status="extension_planned"),
    ]


def validate_conditions(conditions: Sequence[Mapping[str, Any]]) -> bool:
    _need(isinstance(conditions, Sequence) and not isinstance(conditions, (str, bytes)), "conditions must be a list")
    _need(len(conditions) == 26, "condition registry count drift")
    seen: set[str] = set()
    for index, row in enumerate(conditions):
        _need(isinstance(row, Mapping), f"conditions[{index}] must be an object")
        cid = row.get("condition_id")
        _need(isinstance(cid, str) and cid and cid not in seen, f"duplicate condition_id: {cid}")
        seen.add(cid)
        _need(row.get("boundary") in BOUNDARIES, f"{cid}: boundary drift")
        _need(row.get("status") in STATUS, f"{cid}: status drift")
        _need(row.get("paired_clean_required") is True, f"{cid}: clean pairing disabled")
        _need(row.get("condition_hidden_from_policy") is True, f"{cid}: condition not hidden")
        _need(row.get("severity_levels") == list(SEVERITIES), f"{cid}: severity drift")
        _need(isinstance(row.get("source_names"), list) and row["source_names"], f"{cid}: source missing")
        _need(isinstance(row.get("required_receipts"), list) and len(row["required_receipts"]) == 5, f"{cid}: receipt contract drift")
        _need("strict" in row.get("score_fields", []) and "relaxed" in row.get("score_fields", []), f"{cid}: score fields incomplete")
        if row.get("ood"):
            _need(cid == "ood_unseen_object", f"unexpected OOD condition: {cid}")
            _need(row.get("status") == "extension_planned", "OOD condition cannot be admitted without exposure proof")
    _need({row["boundary"] for row in conditions} == set(BOUNDARIES), "not all process boundaries are covered")
    _need(sum(row["status"] == "contract_specified" for row in conditions) == 22, "contract-specified condition count drift")
    _need(sum(row["status"] == "extension_planned" for row in conditions) == 4, "extension condition count drift")
    return True


def build_registry() -> dict[str, Any]:
    conditions = build_conditions()
    validate_conditions(conditions)
    source_rows = []
    for name, path in SOURCE_FILES.items():
        _need(path.is_file(), f"missing source file: {path}")
        source_rows.append({"name": name, "path": str(path.relative_to(ROOT)).replace("\\", "/"), "sha256": _sha(path)})
    body: dict[str, Any] = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "schema_version": "full-process-condition-registry-v1",
        "status": "contract_specified_score_free",
        "boundaries": list(BOUNDARIES),
        "severity_levels": list(SEVERITIES),
        "conditions": conditions,
        "summary": {
            "condition_count": len(conditions),
            "contract_specified_count": sum(row["status"] == "contract_specified" for row in conditions),
            "extension_planned_count": sum(row["status"] == "extension_planned" for row in conditions),
            "by_boundary": {boundary: sum(row["boundary"] == boundary for row in conditions) for boundary in BOUNDARIES},
            "ood_condition_count": sum(bool(row["ood"]) for row in conditions),
        },
        "source_artifacts": source_rows,
        "score_boundary": dict(SCORE_BOUNDARY),
        "sealed_holdout_touched": False,
        "notes": [
            "This registry does not create trials or scores.",
            "Every non-clean row is paired to a same-task/seed clean row.",
            "NC, not_run and invalid remain explicit states.",
            "OOD rows require a separate exposure manifest before admission.",
        ],
    }
    body["registry_sha256"] = digest(body)
    return body


def validate_registry(value: Mapping[str, Any], *, check_digest: bool = True) -> bool:
    _need(value.get("protocol") == PROTOCOL, "protocol drift")
    _need(value.get("experiment") == EXPERIMENT, "experiment drift")
    conditions = value.get("conditions")
    _need(isinstance(conditions, list), "conditions missing")
    validate_conditions(conditions)
    _need(value.get("boundaries") == list(BOUNDARIES), "boundary list drift")
    _need(value.get("severity_levels") == list(SEVERITIES), "severity list drift")
    _need(value.get("score_boundary") == SCORE_BOUNDARY, "score boundary drift")
    _need(value.get("sealed_holdout_touched") is False, "sealed holdout touched")
    summary = value.get("summary", {})
    _need(summary.get("condition_count") == 26, "condition summary drift")
    _need(summary.get("contract_specified_count") == 22, "contract-specified condition summary drift")
    _need(summary.get("extension_planned_count") == 4, "extension summary drift")
    if check_digest:
        observed = value.get("registry_sha256")
        _need(isinstance(observed, str), "registry_sha256 missing")
        _need(observed == digest({key: val for key, val in value.items() if key != "registry_sha256"}), "registry digest drift")
    return True


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    value = build_registry()
    validate_registry(value)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": value["status"],
        "condition_count": value["summary"]["condition_count"],
        "contract_specified_count": value["summary"]["contract_specified_count"],
        "extension_planned_count": value["summary"]["extension_planned_count"],
        "registry_sha256": value["registry_sha256"],
        "out": str(args.out),
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
