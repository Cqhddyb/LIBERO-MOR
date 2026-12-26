"""Compile the ASPIRE-to-VLA-Diag condition profile.

This package is the host-owned seam between the documented RoboRSIBench ASPIRE
policy lifecycle and the VLA-Diag full-process checker.  It deliberately does
not run a policy, start SAM3/Contact-GraspNet, import ``done()``, or create a
physical trial.  It emits a paired, fail-closed execution profile that a real
runner can consume after the ASPIRE policy tree has passed Codex 049 preflight.

The important boundary is that ASPIRE supplies the RUA execution front-end
(Policy/BasePolicy, plan -> run -> inspect, model/service/skill provenance),
while VLA-Diag owns condition injection, independent physical checking,
strict/strict20/relaxed/weak outcomes, and CPU/no-render replay.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

PROTOCOL = "vla-diag-rua-roborsibench-aspire-condition-profile-v1"
EXPERIMENT = "codex-067-rua-aspire-condition-profile"
DOC_URL = "https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/policy-library/aspire/"
UPSTREAM_COMMIT = "fa00f0ef2bc1d91d594b9aa502c22133c9f538f7"
ENTRYPOINT = "policy.py:Policy(BasePolicy)"
PHASES = ("playground", "exam")
EXAM_PROTOCOLS = ("direct", "transfer")
SCORE_BOUNDARY = {
    "physical_trials": 0,
    "model_scores": 0,
    "official_score_imported": False,
    "native_vla_leaderboard": False,
}
SEALED_HOLDOUT_TOUCHED = False


class ProfileError(ValueError):
    """Raised when a condition profile is not safe to execute or score."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise ProfileError(message)


def digest(value: Any) -> str:
    raw = json.dumps(
        value,
        allow_nan=False,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _safe_token(value: str, name: str) -> str:
    _need(isinstance(value, str) and value and value == value.strip(),
          f"{name} must be a non-empty token")
    _need(all(ch.isalnum() or ch in "-_" for ch in value),
          f"{name} contains an unsafe character")
    return value


# These are host-side interventions.  The policy must not receive the hidden
# condition label; otherwise the RUA could branch on the test rather than
# demonstrate robustness.
CONDITION_SPECS: dict[str, dict[str, Any]] = {
    "clean": {
        "boundary": "none",
        "injection": "none",
        "api_surfaces": [],
        "diagnostic_axes": [],
        "paired_clean_required": False,
        "ood": False,
        "notes": "paired reference; no host perturbation",
    },
    "vision_occlusion": {
        "boundary": "observation",
        "injection": "camera_frame",
        "api_surfaces": ["api.read"],
        "diagnostic_axes": ["sensor_dependence", "failure_stage"],
        "paired_clean_required": True,
        "ood": False,
        "notes": "host-owned visual corruption with unchanged task/state",
    },
    "language_paraphrase": {
        "boundary": "task_input",
        "injection": "instruction_text",
        "api_surfaces": ["api.read"],
        "diagnostic_axes": ["language_grounding", "task_generalization"],
        "paired_clean_required": True,
        "ood": False,
        "notes": "semantic-preserving instruction rewrite; policy does not see the label",
    },
    "language_ambiguity": {
        "boundary": "task_input",
        "injection": "instruction_text",
        "api_surfaces": ["api.read", "policy.decision"],
        "diagnostic_axes": ["language_grounding", "abstention_or_clarification"],
        "paired_clean_required": True,
        "ood": True,
        "notes": "ambiguous instruction; clarify/abstain must be logged rather than silently scored as success",
    },
    "proprio_dropout": {
        "boundary": "observation",
        "injection": "robot_state",
        "api_surfaces": ["robot.get_state", "api.read"],
        "diagnostic_axes": ["proprio_dependence", "closed_loop_control"],
        "paired_clean_required": True,
        "ood": False,
        "notes": "host masks an authorized proprioceptive field; no fabricated state is allowed",
    },
    "action_delay": {
        "boundary": "execution",
        "injection": "api.action_ack",
        "api_surfaces": ["api.action"],
        "diagnostic_axes": ["real_time_control", "queue_starvation", "recovery"],
        "paired_clean_required": True,
        "ood": False,
        "notes": "delay is applied after the policy emits an action and is recorded by the host",
    },
    "environment_intervention": {
        "boundary": "world",
        "injection": "mid_episode_object_pose",
        "api_surfaces": ["api.read", "api.action"],
        "diagnostic_axes": ["recovery", "memory", "failure_stage"],
        "paired_clean_required": True,
        "ood": False,
        "notes": "pre-registered object relocation; intervention timing is hidden from the policy",
    },
    "ood_unseen_object": {
        "boundary": "task_scene",
        "injection": "held_out_object_identity",
        "api_surfaces": ["api.read", "api.robot.plan_ee"],
        "diagnostic_axes": ["ood_generalization", "language_grounding"],
        "paired_clean_required": True,
        "ood": True,
        "notes": "only admissible when the scene/task contract proves the object is held out from the policy's declared exposure",
    },
}

REQUIRED_EXAM_EVIDENCE = (
    "plan.json",
    "run-receipt.json",
    "model-usage.json",
    "ports.json",
    "service-health.json",
    "behavior/frozen-manifest.sha256",
    "host-condition-receipt.json",
    "checker-receipt.json",
    "cpu-replay-receipt.json",
)
REQUIRED_EXAM_GATES = (
    "independent_vla_diag_checker",
    "cpu_no_render_replay",
    "strict",
    "strict20",
    "relaxed",
    "weak_success",
    "host_condition_receipt",
)


def _normalize_seeds(seeds: Sequence[int]) -> list[int]:
    values = [int(seed) for seed in seeds]
    _need(values, "at least one seed is required")
    _need(len(values) == len(set(values)), "seeds must be unique")
    _need(all(seed >= 0 for seed in values), "seeds must be non-negative")
    return values


def _normalize_conditions(conditions: Sequence[str]) -> tuple[list[str], list[str]]:
    requested = [_safe_token(str(value), "condition") for value in conditions]
    _need(requested, "at least one condition is required")
    _need(len(requested) == len(set(requested)), "conditions must be unique")
    unknown = sorted(set(requested) - set(CONDITION_SPECS))
    _need(not unknown, f"unknown conditions: {', '.join(unknown)}")
    # Paired design is a benchmark invariant.  Add the clean reference rather
    # than allowing a caller to accidentally launch an unpaired condition.
    effective = ["clean"] + [value for value in requested if value != "clean"]
    return requested, effective


def _run_id(*, phase: str, protocol: str, scene: str, target: str,
            seed: int, condition: str) -> str:
    return f"aspire-{phase}-{protocol}-{scene}-{target}-seed{seed}-{condition}"


def _row(*, phase: str, protocol: str, scene: str, target: str, seed: int,
         condition: str, output_root: Path | None) -> dict[str, Any]:
    spec = CONDITION_SPECS[condition]
    exam = phase == "exam"
    transfer = protocol == "transfer"
    row: dict[str, Any] = {
        "run_id": _run_id(phase=phase, protocol=protocol, scene=scene,
                           target=target, seed=seed, condition=condition),
        "scene": scene,
        "target": target,
        "seed": seed,
        "phase": phase,
        "protocol": protocol,
        "condition": condition,
        "condition_boundary": spec["boundary"],
        "condition_injection": spec["injection"],
        "api_surfaces": list(spec["api_surfaces"]),
        "diagnostic_axes": list(spec["diagnostic_axes"]),
        "ood": bool(spec["ood"]),
        "fault_label_hidden_from_policy": True,
        "paired_key": f"{scene}:{target}:seed{seed}:{phase}:{protocol}",
        "paired_clean_required": bool(spec["paired_clean_required"]),
        "score_eligible": exam,
        "reset_allowed": not exam,
        "skill_write_allowed": not exam,
        "official_done_is_not_score": True,
        "requires": [],
        "required_evidence": [],
        "notes": spec["notes"],
    }
    if output_root is not None:
        row["output_dir"] = str(output_root / protocol / scene / target / f"seed{seed}" / condition / phase)
    if not exam:
        row["requires"] = ["host_trace", "model_usage"]
        row["required_evidence"] = ["plan.json", "run-receipt.json", "model-usage.json"]
        return row

    row["requires"] = list(REQUIRED_EXAM_GATES)
    row["required_evidence"] = list(REQUIRED_EXAM_EVIDENCE)
    if transfer:
        row["requires"] += ["source_exam_dependency", "frozen_skill_manifest"]
        row["source_exam_dependency"] = {
            "required": True,
            "same_scene_source": False,
            "source_run_id": None,
            "dependency_must_be_declared": True,
        }
    else:
        row["requires"] += ["frozen_skill_manifest"]
    return row


def compile_profile(*, scene: str, target: str, seeds: Sequence[int],
                    conditions: Sequence[str], include_playground: bool = True,
                    include_direct_exam: bool = True,
                    include_transfer_exam: bool = True,
                    output_root: Path | None = None,
                    policy_root: Path | None = None,
                    runtime_launcher: Path | None = None) -> dict[str, Any]:
    scene = _safe_token(scene, "scene")
    target = _safe_token(target, "target")
    normalized_seeds = _normalize_seeds(seeds)
    requested, effective = _normalize_conditions(conditions)
    _need(include_playground or include_direct_exam or include_transfer_exam,
          "at least one lifecycle phase must be enabled")

    rows: list[dict[str, Any]] = []
    for seed in normalized_seeds:
        for condition in effective:
            if include_playground:
                rows.append(_row(phase="playground", protocol="direct", scene=scene,
                                 target=target, seed=seed, condition=condition,
                                 output_root=output_root))
            if include_direct_exam:
                rows.append(_row(phase="exam", protocol="direct", scene=scene,
                                 target=target, seed=seed, condition=condition,
                                 output_root=output_root))
            if include_transfer_exam:
                rows.append(_row(phase="exam", protocol="transfer", scene=scene,
                                 target=target, seed=seed, condition=condition,
                                 output_root=output_root))

    profile: dict[str, Any] = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "status": "compiled",
        "source_document": DOC_URL,
        "source_contract": {
            "external_frontend": "RoboRSIBench/ASPIRE",
            "policy_entrypoint": ENTRYPOINT,
            "upstream_commit": UPSTREAM_COMMIT,
            "required_policy_tree": [
                "policy.py",
                "upstream/",
                "aspire_runtime/",
                "prompts/",
                "ports.json",
            ],
            "lifecycle": ["plan", "run", "inspect"],
            "service_contract": {
                "sam3": {"default_port": 8114, "health_check_required": True},
                "contact_graspnet": {"default_port": 8115, "health_check_required": True},
                "services_started_by_evaluator": False,
            },
            "model_usage_boundary": {
                "gateway_methods": ["api.model.open", "api.model.coding"],
                "policy_methods": ["api.model.request", "api.model.report"],
                "usage_receipt_required": True,
            },
        },
        "binding": {
            "policy_root": str(policy_root.expanduser().resolve()) if policy_root else None,
            "runtime_launcher": str(runtime_launcher.expanduser().resolve()) if runtime_launcher else None,
            "output_root": str(output_root.expanduser().resolve()) if output_root else None,
            "runner_binding": "codex-062-rua-aspire-runner-binding",
            "evidence_gate": "codex-064-rua-aspire-evidence-gate",
            "lifecycle_matrix": "codex-066-rua-aspire-lifecycle-matrix",
            "card_bridge": "codex-058-rua-aspire-diagnostic-card-bridge",
        },
        "request": {
            "scene": scene,
            "target": target,
            "seeds": normalized_seeds,
            "conditions_requested": requested,
            "conditions_effective": effective,
            "paired_design": True,
            "condition_labels_hidden_from_policy": True,
        },
        "rows": rows,
        "row_count": len(rows),
        "admission": {
            "playground_rows_score_eligible": False,
            "exam_rows_are_candidate_scores_only": True,
            "independent_checker_required": True,
            "cpu_no_render_replay_required": True,
            "host_condition_receipt_required": True,
            "official_done_is_not_score": True,
            "official_score_imported": False,
        },
        "score_boundary": dict(SCORE_BOUNDARY),
        "sealed_holdout_touched": SEALED_HOLDOUT_TOUCHED,
    }
    return validate_profile(profile)


def validate_profile(profile: Mapping[str, Any]) -> dict[str, Any]:
    _need(profile.get("protocol") == PROTOCOL, "protocol drift")
    _need(profile.get("experiment") == EXPERIMENT, "experiment drift")
    _need(profile.get("source_document") == DOC_URL, "source document drift")
    source = profile.get("source_contract")
    _need(isinstance(source, Mapping), "source_contract must be an object")
    _need(source.get("policy_entrypoint") == ENTRYPOINT, "policy entrypoint drift")
    _need(source.get("upstream_commit") == UPSTREAM_COMMIT, "upstream commit drift")
    _need(source.get("lifecycle") == ["plan", "run", "inspect"], "lifecycle drift")
    services = source.get("service_contract")
    _need(isinstance(services, Mapping), "service contract missing")
    _need(services.get("sam3", {}).get("default_port") == 8114, "sam3 port drift")
    _need(services.get("contact_graspnet", {}).get("default_port") == 8115, "contact_graspnet port drift")
    _need(profile.get("score_boundary") == SCORE_BOUNDARY, "score boundary drift")
    _need(profile.get("sealed_holdout_touched") is False, "sealed holdout touched")
    admission = profile.get("admission")
    _need(isinstance(admission, Mapping), "admission must be an object")
    _need(admission.get("official_score_imported") is False, "official score import is forbidden")
    _need(profile.get("request", {}).get("condition_labels_hidden_from_policy") is True,
          "condition labels must be hidden from policy")
    rows = profile.get("rows")
    _need(isinstance(rows, list) and rows, "rows must be a non-empty list")
    _need(profile.get("row_count") == len(rows), "row_count drift")
    ids: set[str] = set()
    paired: dict[tuple[Any, ...], set[str]] = {}
    for row in rows:
        _need(isinstance(row, Mapping), "row must be an object")
        run_id = row.get("run_id")
        _need(isinstance(run_id, str) and run_id not in ids, "duplicate run_id")
        ids.add(run_id)
        _need(row.get("phase") in PHASES, "invalid phase")
        _need(row.get("protocol") in ("direct", "transfer"), "invalid protocol")
        _need(row.get("condition") in CONDITION_SPECS, "invalid condition")
        _need(row.get("fault_label_hidden_from_policy") is True,
              "fault label must remain hidden")
        key = (row.get("scene"), row.get("target"), row.get("seed"),
               row.get("phase"), row.get("protocol"))
        paired.setdefault(key, set()).add(str(row.get("condition")))
        if row["phase"] == "playground":
            _need(row.get("score_eligible") is False, "playground cannot be score eligible")
            _need(row.get("reset_allowed") is True, "playground must allow reset")
            _need(row.get("skill_write_allowed") is True, "playground must allow skill writes")
            _need(not set(REQUIRED_EXAM_GATES) & set(row.get("requires", [])),
                  "playground cannot require exam gates")
        else:
            _need(row.get("score_eligible") is True, "exam must be score-eligible candidate")
            _need(row.get("reset_allowed") is False, "exam cannot reset")
            _need(row.get("skill_write_allowed") is False, "exam cannot write skills")
            _need(set(REQUIRED_EXAM_GATES) <= set(row.get("requires", [])),
                  "exam is missing an admission gate")
            _need(set(REQUIRED_EXAM_EVIDENCE) <= set(row.get("required_evidence", [])),
                  "exam is missing required evidence")
            if row["protocol"] == "transfer":
                _need("source_exam_dependency" in row.get("requires", []),
                      "transfer exam lacks source dependency")
                _need(isinstance(row.get("source_exam_dependency"), Mapping),
                      "transfer source dependency must be an object")
    for key, conditions in paired.items():
        _need("clean" in conditions, f"missing paired clean reference for {key}")
    return dict(profile)


def build_receipt(profile: Mapping[str, Any]) -> dict[str, Any]:
    checked = validate_profile(profile)
    receipt = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "status": "compiled",
        "profile_sha256": digest(checked),
        "row_count": checked["row_count"],
        "physical_trials": 0,
        "model_scores": 0,
        "score_boundary": dict(SCORE_BOUNDARY),
        "sealed_holdout_touched": False,
        "official_score_imported": False,
    }
    return receipt


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--seeds", nargs="+", type=int, required=True)
    parser.add_argument("--conditions", nargs="+", required=True)
    parser.add_argument("--policy-root", type=Path)
    parser.add_argument("--runtime-launcher", type=Path)
    parser.add_argument("--output-root", type=Path)
    parser.add_argument("--no-playground", action="store_true")
    parser.add_argument("--no-direct-exam", action="store_true")
    parser.add_argument("--no-transfer-exam", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    profile = compile_profile(
        scene=args.scene,
        target=args.target,
        seeds=args.seeds,
        conditions=args.conditions,
        include_playground=not args.no_playground,
        include_direct_exam=not args.no_direct_exam,
        include_transfer_exam=not args.no_transfer_exam,
        policy_root=args.policy_root,
        runtime_launcher=args.runtime_launcher,
        output_root=args.output_root,
    )
    receipt = build_receipt(profile)
    payload = {"profile": profile, "receipt": receipt}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(receipt, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
