"""Bridge RoboRSIBench/ASPIRE runs into the score-free VLA-Diag RUA gate.

RoboRSIBench/ASPIRE is used as the execution front-end (plan -> run -> inspect).
This module does not import an official RoboRSIBench score and never treats
``done`` or a declaration as a VLA-Diag success label.  It inventories the
public ASPIRE evidence, attaches a host-owned condition receipt, and fails
closed until the independent VLA-Diag checker and CPU/no-render replay have
all supplied their own artifacts.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import sys
from typing import Any, Mapping, Sequence

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CLI_DIR = ROOT / "codex-073-rua-roborsibench-aspire-cli-adapter"
PREFLIGHT_DIR = ROOT / "codex-049-rua-aspire-policy-preflight"
DOCS_CONFORMANCE_DIR = ROOT / "codex-086-rua-roborsibench-aspire-docs-conformance"
for path in (CLI_DIR, PREFLIGHT_DIR, DOCS_CONFORMANCE_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
import roborsibench_aspire_cli as cli  # noqa: E402
import aspire_policy_preflight as preflight  # noqa: E402
import roborsibench_aspire_docs_conformance as docs_conformance  # noqa: E402

PROTOCOL = "vla-diag-rua-roborsibench-aspire-operational-bridge-v1"
EXPERIMENT = "codex-082-rua-roborsibench-aspire-operational-bridge"
ADAPTER_REVISION = "c082003"
DOC_URL = "https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/policy-library/aspire/"
SUPPORTED_PROTOCOLS = ("zero-shot", "direct", "transfer")
PHASES = ("playground", "exam")
EXPECTED_UPSTREAM = "fa00f0ef2bc1d91d594b9aa502c22133c9f538f7"
SEALED_LIBERO_OBJECT_TASKS = frozenset({7, 8, 9})
SCORE_BOUNDARY = {
    "physical_trials": 0,
    "model_scores": 0,
    "official_score_imported": False,
    "native_vla_leaderboard": False,
}

# These are the conditions already registered in the full-process benchmark.
# The status describes admission through the ASPIRE front-end, not a claim that
# an injector has already run.  A host-owned receipt is mandatory for every
# non-clean row.
CONDITION_ADMISSION: dict[str, dict[str, Any]] = {
    "clean": {
        "boundary": "none",
        "injection_hook": None,
        "status": "native",
        "mechanism": "no perturbation",
    },
    "vision_occlusion": {
        "boundary": "observation",
        "injection_hook": "camera.rgb.before_policy",
        "status": "host_wrapper_required",
        "mechanism": "observation gateway",
    },
    "vision_gaussian_noise": {
        "boundary": "observation",
        "injection_hook": "camera.rgb.after_decode",
        "status": "host_wrapper_required",
        "mechanism": "deterministic RGB noise gateway",
    },
    "vision_brightness": {
        "boundary": "observation",
        "injection_hook": "camera.rgb.before_policy",
        "status": "host_wrapper_required",
        "mechanism": "deterministic RGB gain gateway",
    },
    "vision_compression": {
        "boundary": "observation",
        "injection_hook": "camera.rgb.before_policy",
        "status": "host_wrapper_required",
        "mechanism": "deterministic RGB quantization gateway",
    },
    "language_paraphrase": {
        "boundary": "language",
        "injection_hook": "instruction.before_policy",
        "status": "host_wrapper_required",
        "mechanism": "task-prompt variant",
    },
    "language_ambiguity": {
        "boundary": "language",
        "injection_hook": "instruction.before_policy",
        "status": "host_wrapper_required",
        "mechanism": "pre-registered ambiguous prompt variant",
    },
    "language_distractor": {
        "boundary": "language",
        "injection_hook": "instruction.before_policy",
        "status": "host_wrapper_required",
        "mechanism": "pre-registered distractor prompt variant",
    },
    "language_typo": {
        "boundary": "language",
        "injection_hook": "instruction.before_policy",
        "status": "host_wrapper_required",
        "mechanism": "pre-registered typo prompt variant",
    },
    "proprio_missing": {
        "boundary": "proprioception",
        "injection_hook": "proprioception.channel.before_policy",
        "status": "host_wrapper_required",
        "mechanism": "explicit zero-fill observation gateway",
    },
    "proprio_joint_state_noise": {
        "boundary": "proprioception",
        "injection_hook": "proprioception.joints.before_policy",
        "status": "host_wrapper_required",
        "mechanism": "deterministic joint-state noise gateway",
    },
    "execution_action_delay": {
        "boundary": "execution",
        "injection_hook": "action.ack.before_next_observation",
        "status": "host_proxy_required",
        "mechanism": "action acknowledgement proxy",
    },
    "execution_action_noise": {
        "boundary": "execution",
        "injection_hook": "action.before_execute",
        "status": "host_proxy_required",
        "mechanism": "deterministic numeric action proxy",
    },
    "execution_action_dropout": {
        "boundary": "execution",
        "injection_hook": "action.before_execute",
        "status": "host_proxy_required",
        "mechanism": "deterministic hold-previous-action proxy",
    },
    "output_stale_action": {
        "boundary": "action_output",
        "injection_hook": "action.queue.before_execute",
        "status": "host_proxy_required",
        "mechanism": "action queue proxy",
    },
}

# The remaining registered conditions are intentionally not silently admitted:
# ASPIRE needs an explicit host hook and a receipt schema before we claim that
# its worker can see exactly the intended perturbation.
REGISTERED_BUT_NOT_YET_ADMITTED = (
    "vision_motion_blur",
    "vision_defocus_blur",
    "vision_shadow",
    "vision_splash",
    "vision_camera_shake",
    "vision_camera_pose_shift",
    "proprio_eef_pose_noise",
    "world_object_dynamics",
    "world_distractor_object",
    "world_environment_intervention",
    "ood_unseen_object",
    "output_early_gripper_release",
)

VLA_DIAG_ARTIFACTS = ("condition_receipt", "trajectory", "checker", "manifest", "replay")
OFFICIAL_ARTIFACT_KEYS = ("plan", "model_usage", "frozen_manifest", "run_trace")


class BridgeError(ValueError):
    """Raised when the ASPIRE-to-VLA-Diag bridge request is unsafe."""


def _canonical(value: Any) -> bytes:
    return json.dumps(
        value,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def digest(value: Any) -> str:
    raw = value if isinstance(value, bytes) else _canonical(value)
    return sha256(raw).hexdigest()


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise BridgeError(message)


def _inside(root: Path, candidate: Path) -> bool:
    try:
        candidate.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return True


def _sha256_file(path: Path) -> str:
    hasher = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


@dataclass(frozen=True)
class EpisodeSpec:
    protocol: str
    phase: str
    scene: str
    target: str
    seed: int
    condition_id: str
    condition_hidden_from_policy: bool
    paired_clean_id: str
    task_suite: str | None = None
    task_id: int | None = None

    def validate(self) -> "EpisodeSpec":
        _need(self.protocol in SUPPORTED_PROTOCOLS, "unsupported RoboRSIBench protocol")
        _need(self.phase in PHASES, "phase must be playground or exam")
        _need(bool(self.scene.strip()), "scene must be non-empty")
        _need(bool(self.target.strip()), "target must be non-empty")
        _need(isinstance(self.seed, int) and self.seed >= 0, "seed must be a non-negative integer")
        _need(bool(self.paired_clean_id.strip()), "paired_clean_id must be non-empty")
        if self.condition_id not in CONDITION_ADMISSION and self.condition_id not in REGISTERED_BUT_NOT_YET_ADMITTED:
            raise BridgeError(f"unknown full-process condition: {self.condition_id}")
        expected_hidden = self.condition_id != "clean"
        _need(
            self.condition_hidden_from_policy is expected_hidden,
            "condition_hidden_from_policy does not match clean/perturbed condition",
        )
        if self.task_suite == "libero_object" and self.task_id in SEALED_LIBERO_OBJECT_TASKS:
            raise BridgeError("sealed libero_object task 7-9 is permanently forbidden")
        return self


def _artifact_info(path: Path | None, *, root: Path) -> dict[str, Any]:
    if path is None:
        return {"status": "missing", "path": None}
    candidate = path.expanduser().resolve()
    _need(_inside(root, candidate), f"artifact escapes run root: {path}")
    if not candidate.is_file():
        return {"status": "missing", "path": str(candidate.relative_to(root))}
    return {
        "status": "found",
        "path": str(candidate.relative_to(root)),
        "bytes": candidate.stat().st_size,
        "sha256": _sha256_file(candidate),
    }


def _read_json(path: Path | None) -> dict[str, Any] | None:
    if path is None:
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise BridgeError(f"cannot read JSON receipt {path}: {exc}") from exc
    _need(isinstance(value, dict), f"JSON receipt must be an object: {path}")
    return value


def _preflight_summary(receipt: Mapping[str, Any] | None) -> dict[str, Any]:
    if receipt is None:
        return {"status": "not_supplied", "verified": False}
    if "protocol" in receipt:
        try:
            preflight.validate_receipt(receipt)
        except Exception as exc:  # noqa: BLE001 - external receipt boundary
            return {"status": "rejected", "verified": False, "error": str(exc)}
    observed_commit = None
    official = receipt.get("official_upstream")
    if isinstance(official, Mapping):
        observed_commit = official.get("observed_commit")
    verified = (
        receipt.get("status") == "passed"
        and receipt.get("sealed_holdout_touched") is False
        and observed_commit == EXPECTED_UPSTREAM
        and receipt.get("score_boundary") == preflight.SCORE_BOUNDARY
    )
    return {
        "status": "passed" if verified else "rejected",
        "verified": verified,
        "receipt_sha256": receipt.get("receipt_sha256"),
        "official_upstream_commit": observed_commit,
        "sealed_holdout_touched": receipt.get("sealed_holdout_touched"),
    }


def _service_summary(receipt: Mapping[str, Any] | None) -> dict[str, Any]:
    if receipt is None:
        return {"status": "not_supplied", "healthy": False}
    state = receipt.get("status")
    healthy = bool(receipt.get("health_check_performed")) and state in {"healthy", "ready", "ok", "running"}
    return {
        "status": state if isinstance(state, str) else "invalid",
        "healthy": healthy,
        "receipt_sha256": receipt.get("receipt_sha256"),
    }


def _condition_summary(spec: EpisodeSpec, receipt: Mapping[str, Any] | None) -> dict[str, Any]:
    contract = CONDITION_ADMISSION.get(spec.condition_id)
    if contract is None:
        return {
            "condition_id": spec.condition_id,
            "status": "not_admitted",
            "host_receipt_verified": False,
        }
    if receipt is None:
        return {
            "condition_id": spec.condition_id,
            **contract,
            "host_receipt_verified": False,
            "receipt_sha256": None,
        }
    required = {
        "condition_id": spec.condition_id,
        "condition_hidden_from_policy": spec.condition_hidden_from_policy,
        "paired_clean_id": spec.paired_clean_id,
        "seed": spec.seed,
    }
    missing = [key for key, value in required.items() if receipt.get(key) != value]
    return {
        "condition_id": spec.condition_id,
        **contract,
        "host_receipt_verified": not missing,
        "receipt_sha256": receipt.get("receipt_sha256"),
        "receipt_errors": missing,
    }


def _official_requirements(spec: EpisodeSpec) -> tuple[str, ...]:
    # The ASPIRE guide documents plan.json and report.json as the per-run
    # evidence pair.  report.json is required for Direct/Transfer Exam rows;
    # model-usage and frozen-manifest files remain optional inventory fields.
    required = ["plan"]
    if spec.phase == "exam" and spec.protocol in {"direct", "transfer"}:
        required.append("report")
    return tuple(required)


def _docs_conformance_summary(receipt: Mapping[str, Any] | None) -> dict[str, Any]:
    if not isinstance(receipt, Mapping):
        return {
            "verified": False,
            "status": "missing",
            "receipt_sha256": None,
            "errors": ["Codex 086 ASPIRE documentation conformance receipt is missing"],
        }
    try:
        docs_conformance.validate_receipt(receipt)
    except (docs_conformance.ConformanceError, TypeError) as exc:
        return {
            "verified": False,
            "status": receipt.get("status"),
            "receipt_sha256": receipt.get("receipt_sha256"),
            "errors": [f"Codex 086 receipt invalid: {exc}"],
        }
    verified = (
        receipt.get("status") == "passed"
        and receipt.get("sealed_holdout_touched") is False
        and receipt.get("score_boundary", {}).get("physical_trials") == 0
        and receipt.get("score_boundary", {}).get("official_score_imported") is False
    )
    return {
        "verified": verified,
        "status": receipt.get("status"),
        "receipt_sha256": receipt.get("receipt_sha256"),
        "errors": [] if verified else ["Codex 086 documentation conformance is not passed"],
    }


def build_episode_receipt(
    spec: EpisodeSpec,
    *,
    run_root: Path,
    condition_receipt: Path | None = None,
    trajectory: Path | None = None,
    checker: Path | None = None,
    manifest: Path | None = None,
    replay: Path | None = None,
    preflight_receipt: Mapping[str, Any] | None = None,
    service_health_receipt: Mapping[str, Any] | None = None,
    docs_conformance_receipt: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a score-free admission receipt for one ASPIRE episode.

    The official output tree is only inventoried and hashed.  VLA-Diag labels
    are not parsed here; the bridge only determines whether an independent
    checker has all of its required evidence.
    """
    spec = spec.validate()
    root = run_root.expanduser().resolve()
    _need(root.is_dir(), "run_root must be an existing directory")
    official = cli.inventory_artifacts(root)
    official_requirements = _official_requirements(spec)
    official_ready = all(
        official["artifacts"].get(name, {}).get("status") == "found"
        for name in official_requirements
    )

    host_paths = {
        "condition_receipt": condition_receipt,
        "trajectory": trajectory,
        "checker": checker,
        "manifest": manifest,
        "replay": replay,
    }
    host_artifacts = {name: _artifact_info(path, root=root) for name, path in host_paths.items()}
    host_ready = all(item["status"] == "found" for item in host_artifacts.values())
    condition_data = _read_json(condition_receipt)
    condition = _condition_summary(spec, condition_data)
    preflight_info = _preflight_summary(preflight_receipt)
    service_info = _service_summary(service_health_receipt)
    docs_info = _docs_conformance_summary(docs_conformance_receipt)

    blocking: list[str] = []
    bridge_contract = CONDITION_ADMISSION.get(spec.condition_id)
    if bridge_contract is None:
        blocking.append("condition is registered but not admitted through the ASPIRE host boundary")
    if not official_ready:
        blocking.append("required RoboRSIBench evidence artifacts are missing or ambiguous")
    if not host_ready:
        blocking.append("VLA-Diag condition/trajectory/checker/manifest/replay artifacts are incomplete")
    if not condition.get("host_receipt_verified", False):
        blocking.append("host-owned condition receipt is missing or mismatched")
    if not preflight_info["verified"]:
        blocking.append("Codex 049 ASPIRE policy preflight is not verified")
    if not docs_info["verified"]:
        blocking.append("Codex 086 ASPIRE documentation conformance is not verified")
    if not service_info["healthy"]:
        blocking.append("SAM3 and Contact-GraspNet service health is not verified")
    if spec.phase != "exam":
        blocking.append("Playground is never score-eligible")

    ready = not blocking
    body: dict[str, Any] = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "adapter_revision": ADAPTER_REVISION,
        "documentation": DOC_URL,
        "episode": {
            "protocol": spec.protocol,
            "phase": spec.phase,
            "scene": spec.scene,
            "target": spec.target,
            "seed": spec.seed,
            "condition_id": spec.condition_id,
            "condition_hidden_from_policy": spec.condition_hidden_from_policy,
            "paired_clean_id": spec.paired_clean_id,
            "task_suite": spec.task_suite,
            "task_id": spec.task_id,
        },
        "execution_frontend": {
            "owner": "RoboRSIBench/ASPIRE",
            "lifecycle": ["plan", "run", "inspect"],
            "official_declaration_is_score": False,
        },
        "condition_bridge": condition,
        "official_evidence": {
            "inventory": official,
            "required_artifacts": list(official_requirements),
            "ready": official_ready,
            "score_fields_parsed": False,
        },
        "vla_diag_evidence": {
            "artifacts": host_artifacts,
            "ready": host_ready,
            "required_artifacts": list(VLA_DIAG_ARTIFACTS),
            "labels_parsed": False,
        },
        "preflight": preflight_info,
        "docs_conformance": docs_info,
        "service_health": service_info,
        "admission": {
            "ready_for_independent_checker": ready,
            "requires_independent_vla_diag_checker": True,
            "requires_cpu_no_render_replay": True,
            "official_score_imported": False,
            "native_vla_leaderboard": False,
            "score_eligible": False,
        },
        "blocking_reasons": blocking,
        "score_boundary": dict(SCORE_BOUNDARY),
        "sealed_holdout_touched": False,
        "status": "ready_for_independent_checker" if ready else "blocked",
    }
    body["receipt_sha256"] = digest(body)
    return body


def validate_receipt(receipt: Mapping[str, Any]) -> bool:
    _need(receipt.get("protocol") == PROTOCOL, "bridge protocol drift")
    _need(receipt.get("experiment") == EXPERIMENT, "bridge experiment drift")
    _need(receipt.get("score_boundary") == SCORE_BOUNDARY, "score boundary drift")
    _need(receipt.get("sealed_holdout_touched") is False, "sealed holdout touched")
    _need(receipt.get("admission", {}).get("official_score_imported") is False, "official score imported")
    _need(isinstance(receipt.get("docs_conformance"), Mapping),
          "docs conformance field missing")
    observed = receipt.get("receipt_sha256")
    _need(isinstance(observed, str), "receipt_sha256 missing")
    expected = digest({key: value for key, value in receipt.items() if key != "receipt_sha256"})
    _need(observed == expected, "bridge receipt digest drift")
    _need(receipt.get("status") in {"blocked", "ready_for_independent_checker"}, "invalid bridge status")
    return True


def build_support_matrix() -> dict[str, Any]:
    rows = []
    for condition_id, contract in CONDITION_ADMISSION.items():
        rows.append({"condition_id": condition_id, **contract, "score_eligible": False})
    for condition_id in REGISTERED_BUT_NOT_YET_ADMITTED:
        rows.append({
            "condition_id": condition_id,
            "status": "not_admitted",
            "mechanism": "requires an explicit ASPIRE host hook and receipt",
            "score_eligible": False,
        })
    body: dict[str, Any] = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "adapter_revision": ADAPTER_REVISION,
        "source": DOC_URL,
        "rows": rows,
        "score_boundary": dict(SCORE_BOUNDARY),
        "physical_trials": 0,
        "model_scores": 0,
        "official_score_imported": False,
        "sealed_holdout_touched": False,
    }
    body["matrix_sha256"] = digest(body)
    return body


def _read_optional_json(path: Path | None) -> dict[str, Any] | None:
    return _read_json(path) if path is not None else None


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-root", type=Path)
    parser.add_argument("--protocol", choices=SUPPORTED_PROTOCOLS)
    parser.add_argument("--phase", choices=PHASES)
    parser.add_argument("--scene")
    parser.add_argument("--target")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--condition-id")
    parser.add_argument("--condition-hidden-from-policy", action="store_true")
    parser.add_argument("--paired-clean-id")
    parser.add_argument("--task-suite")
    parser.add_argument("--task-id", type=int)
    parser.add_argument("--condition-receipt", type=Path)
    parser.add_argument("--trajectory", type=Path)
    parser.add_argument("--checker", type=Path)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--preflight-receipt", type=Path)
    parser.add_argument("--docs-conformance-receipt", type=Path)
    parser.add_argument("--service-health", type=Path)
    parser.add_argument("--support-matrix", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)

    if args.support_matrix:
        matrix = build_support_matrix()
        args.support_matrix.parent.mkdir(parents=True, exist_ok=True)
        args.support_matrix.write_text(json.dumps(matrix, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(json.dumps({"status": "planned_only", "matrix_sha256": matrix["matrix_sha256"], "out": str(args.support_matrix)}, sort_keys=True))
        return 0

    required = (args.run_root, args.protocol, args.phase, args.scene, args.target, args.seed, args.condition_id, args.paired_clean_id, args.out)
    if any(value is None for value in required):
        parser.error("run receipt mode requires --run-root, --protocol, --phase, --scene, --target, --seed, --condition-id, --paired-clean-id, and --out")
    spec = EpisodeSpec(
        protocol=args.protocol,
        phase=args.phase,
        scene=args.scene,
        target=args.target,
        seed=args.seed,
        condition_id=args.condition_id,
        condition_hidden_from_policy=args.condition_hidden_from_policy,
        paired_clean_id=args.paired_clean_id,
        task_suite=args.task_suite,
        task_id=args.task_id,
    )
    receipt = build_episode_receipt(
        spec,
        run_root=args.run_root,
        condition_receipt=args.condition_receipt,
        trajectory=args.trajectory,
        checker=args.checker,
        manifest=args.manifest,
        replay=args.replay,
        preflight_receipt=_read_optional_json(args.preflight_receipt),
        docs_conformance_receipt=_read_optional_json(args.docs_conformance_receipt),
        service_health_receipt=_read_optional_json(args.service_health),
    )
    validate_receipt(receipt)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(receipt, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": receipt["status"], "ready": receipt["admission"]["ready_for_independent_checker"], "out": str(args.out)}, sort_keys=True))
    return 0 if receipt["status"] == "ready_for_independent_checker" else 2


if __name__ == "__main__":
    raise SystemExit(main())
