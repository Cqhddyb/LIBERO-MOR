"""Build a fail-closed launch plan for the documented RoboRSIBench ASPIRE runner.

This module does not start a third-party service, execute a policy, or create a
physical trial.  It turns the public ASPIRE command sequence into an auditable
plan that VLA-Diag can hand to a trusted runtime after the policy preflight has
passed.  The official ASPIRE result remains external evidence; independent
VLA-Diag checking and replay are still required for admission.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
from typing import Any, Mapping, Sequence

HERE = Path(__file__).resolve().parent
PREFLIGHT_DIR = HERE.parent / "codex-049-rua-aspire-policy-preflight"
if str(PREFLIGHT_DIR) not in sys.path:
    sys.path.insert(0, str(PREFLIGHT_DIR))
import aspire_policy_preflight as preflight  # noqa: E402

PROTOCOL = "vla-diag-rua-roborsibench-aspire-runner-binding-v1"
EXPERIMENT = "codex-062-rua-aspire-runner-binding"
SUPPORTED_PROTOCOLS = ("direct", "transfer")
SCORE_BOUNDARY = {
    "physical_trials": 0,
    "model_scores": 0,
    "official_score_imported": False,
    "native_vla_leaderboard": False,
}
SEALED_HOLDOUT_TOUCHED = False
ACKNOWLEDGEMENT = "I_CONFIRM_A_REAL_RUA_RUN"


class RunnerBindingError(ValueError):
    pass


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise RunnerBindingError(message)


def _digest(value: Any) -> str:
    raw = json.dumps(value, allow_nan=False, sort_keys=True,
                     separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _safe_token(value: str, name: str) -> str:
    _need(isinstance(value, str) and value and value == value.strip(),
          f"{name} must be a non-empty token")
    _need(all(ch.isalnum() or ch in "-_" for ch in value),
          f"{name} contains an unsafe character")
    return value


def _load_receipt(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RunnerBindingError(f"cannot read preflight receipt: {exc}") from exc
    _need(isinstance(value, dict), "preflight receipt must be a JSON object")
    try:
        preflight.validate_receipt(value)
    except Exception as exc:  # preflight has its own typed error
        raise RunnerBindingError(f"invalid preflight receipt: {exc}") from exc
    _need(value.get("status") == "passed", "policy preflight is not passed")
    _need(value.get("sealed_holdout_touched") is False,
          "sealed holdout flag must remain false")
    return value


def _resolve_executable(executable: str) -> str | None:
    path = Path(executable).expanduser()
    if path.is_file():
        return str(path.resolve())
    return shutil.which(executable)


def build_launch_plan(*, policy_root: Path, runtime_launcher: Path,
                      output_root: Path, protocol: str, scene: str, target: str,
                      preflight_receipt: Path | None = None,
                      executable: str = "roborsibench") -> dict[str, Any]:
    _need(protocol in SUPPORTED_PROTOCOLS, f"unsupported ASPIRE protocol: {protocol}")
    _safe_token(scene, "scene")
    _safe_token(target, "target")
    policy_root = policy_root.expanduser().resolve()
    runtime_launcher = runtime_launcher.expanduser().resolve()
    output_root = output_root.expanduser().resolve()
    _need(policy_root.is_dir(), "policy root does not exist")
    _need(runtime_launcher.is_file(), "runtime launcher does not exist")
    _need(output_root != policy_root and policy_root not in output_root.parents,
          "output root must not be inside policy root")

    preflight_obj: dict[str, Any] | None = None
    if preflight_receipt is not None:
        preflight_obj = _load_receipt(preflight_receipt.expanduser().resolve())
        observed_root = Path(str(preflight_obj.get("policy_root", ""))).expanduser().resolve()
        _need(observed_root == policy_root,
              "preflight policy_root does not match launch policy_root")

    runner_path = _resolve_executable(executable)
    policy_arg = str(policy_root)
    launcher_arg = str(runtime_launcher)
    output_arg = str(output_root)
    inspect_root = output_root / protocol / scene
    plan_cmd = [executable, "plan", "--protocol", protocol,
                "--scene", scene, "--target", target]
    run_cmd = [executable, "run", "--protocol", protocol,
               "--scene", scene, "--target", target,
               "--policy", policy_arg,
               "--runtime-launcher", launcher_arg,
               "--output", output_arg]
    inspect_cmd = [executable, "inspect", str(inspect_root)]
    status = "ready" if preflight_obj is not None and runner_path else (
        "awaiting_preflight" if preflight_obj is None else "awaiting_runner")
    body = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "status": "dry_run",
        "launch_status": status,
        "request": {
            "protocol": protocol,
            "scene": scene,
            "target": target,
            "policy_root": str(policy_root),
            "runtime_launcher": str(runtime_launcher),
            "output_root": str(output_root),
        },
        "runner": {
            "requested_executable": executable,
            "resolved_executable": runner_path,
            "available": runner_path is not None,
            "services_started_by_evaluator": False,
        },
        "commands": {
            "plan": plan_cmd,
            "run": run_cmd,
            "inspect": inspect_cmd,
        },
        "preflight": {
            "receipt_path": str(preflight_receipt.expanduser().resolve()) if preflight_receipt else None,
            "status": preflight_obj.get("status") if preflight_obj else "not_provided",
            "receipt_sha256": preflight_obj.get("receipt_sha256") if preflight_obj else None,
        },
        "admission": {
            "physical_trial_created": False,
            "official_score_imported": False,
            "requires_worker_ipc_receipt": True,
            "requires_service_health_receipt": True,
            "requires_aspire_evidence_receipt": True,
            "requires_independent_checker": True,
            "requires_cpu_no_render_replay": True,
        },
        "score_boundary": dict(SCORE_BOUNDARY),
        "sealed_holdout_touched": SEALED_HOLDOUT_TOUCHED,
    }
    body["launch_plan_sha256"] = _digest(body)
    return body


def validate_launch_plan(plan: Mapping[str, Any]) -> bool:
    _need(isinstance(plan, Mapping), "launch plan must be a mapping")
    _need(plan.get("protocol") == PROTOCOL, "launch protocol drift")
    _need(plan.get("experiment") == EXPERIMENT, "experiment drift")
    _need(plan.get("status") == "dry_run", "only dry-run plans are admitted here")
    _need(plan.get("score_boundary") == SCORE_BOUNDARY, "score boundary drift")
    _need(plan.get("sealed_holdout_touched") is False, "sealed holdout touched")
    _need(plan.get("admission", {}).get("official_score_imported") is False,
          "official score cannot enter the binding")
    digest = plan.get("launch_plan_sha256")
    _need(isinstance(digest, str), "launch plan digest missing")
    body = {key: value for key, value in plan.items() if key != "launch_plan_sha256"}
    _need(digest == _digest(body), "launch plan digest drift")
    return True


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy-root", type=Path, required=True)
    parser.add_argument("--runtime-launcher", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--protocol", choices=SUPPORTED_PROTOCOLS, required=True)
    parser.add_argument("--scene", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--preflight-receipt", type=Path)
    parser.add_argument("--executable", default="roborsibench")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    plan = build_launch_plan(
        policy_root=args.policy_root,
        runtime_launcher=args.runtime_launcher,
        output_root=args.output_root,
        protocol=args.protocol,
        scene=args.scene,
        target=args.target,
        preflight_receipt=args.preflight_receipt,
        executable=args.executable,
    )
    validate_launch_plan(plan)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(plan, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": plan["launch_status"], "out": str(args.out)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
