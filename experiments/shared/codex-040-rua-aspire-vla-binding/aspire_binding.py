"""Bind the documented RoboRSIBench ASPIRE policy lifecycle to VLA-Diag.

This is a score-free preparation boundary.  It verifies a live official-format
policy tree, creates the documented RoboRSIBench run plan, and binds one
non-sealed LIBERO task cell to the VLA-Diag host/check/replay contract.  It does
not start ASPIRE, third-party services, or a physical trial.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for relative in ("codex-033-rua-aspire", "codex-036-rua-aspire-interop",
                 "codex-038-rua-aspire-evidence"):
    path = ROOT / relative
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import aspire_evidence as evidence  # noqa: E402
import aspire_external as external  # noqa: E402
import aspire_run as interop  # noqa: E402


PROTOCOL = "vla-diag-rua-aspire-binding-v1"
ADAPTER_REVISION = "c040000"
SOURCE_DOCUMENT = "RoboRSIBench ASPIRE policy-library integration"
SEALED_SUITE = "libero_object"
SEALED_TASK_IDS = frozenset({7, 8, 9})
TASK_FIELDS = ("suite", "task_id", "seed_index", "init_state_id", "sealed_holdout_touched")
SCORE_BOUNDARY = {
    "official_aspire_score_claimed": False,
    "native_vla_leaderboard": False,
    "physical_trials": 0,
    "model_scores": 0,
}
REQUIRED_EVIDENCE = (
    "plan.json",
    "model-usage.json",
    "behavior/frozen-manifest.sha256",
    "manual_service_health_receipt",
    "external_worker_ipc_receipt",
    "Exam_trace_and_agent_declaration",
    "independent_host_check",
    "strict_replay_digest",
)


def encode(value: Any) -> bytes:
    return json.dumps(value, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode()


def digest(value: Any) -> str:
    raw = value if isinstance(value, bytes) else encode(value)
    return sha256(raw).hexdigest()


def need(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def validate_task(task: dict[str, Any]) -> dict[str, Any]:
    need(type(task) is dict and set(task) == set(TASK_FIELDS),
         "task binding fields drift")
    need(type(task["suite"]) is str and task["suite"], "invalid task suite")
    for key in ("task_id", "seed_index", "init_state_id"):
        value = task[key]
        need(type(value) is int and not isinstance(value, bool) and value >= 0,
             f"invalid task field: {key}")
    need(type(task["sealed_holdout_touched"]) is bool,
         "invalid sealed-holdout flag")
    if task["suite"] == SEALED_SUITE and task["task_id"] in SEALED_TASK_IDS:
        raise ValueError("sealed libero_object task 7--9 cannot be bound")
    need(task["sealed_holdout_touched"] is False,
         "sealed holdout must remain untouched")
    return dict(task)


def _host_mapping() -> dict[str, Any]:
    return {
        "physical_executor": "VLA-Diag LIBERO host",
        "observation": "ASPIRE api.read -> VLA-Diag authorized frame snapshot",
        "planning": "ASPIRE api.robot.plan_ee/plan_motion -> host planner receipt",
        "action": "ASPIRE api.action -> bounded VLA-Diag action admission and execution receipt",
        "declaration": "ASPIRE api.done/api.give_up -> declaration only; independent Check decides success",
        "playground_exam": "Playground -> submit/frozen manifest -> Exam",
        "services": "host manually starts SAM3 and Contact-GraspNet; evaluator does not start them",
        "score_owner": "VLA-Diag strict/strict20/relaxed/recovery/replay receipts",
    }


def build_binding(*, policy_root: Path, output_root: Path, scene: str,
                  target: str, runtime_launcher: str, protocol: str,
                  task: dict[str, Any], policy_id: str,
                  requested_keys: list[str], available_keys: list[str] | None = None) -> dict[str, Any]:
    root = Path(policy_root).resolve(strict=True)
    need(root.is_dir(), "policy root is not a directory")
    task = validate_task(task)
    manifest = external.build_manifest(
        root,
        adapter_revision=ADAPTER_REVISION,
        requested_keys=requested_keys,
        available_keys=available_keys,
        policy_id=policy_id,
    )
    # The live tree is rebuilt a second time by the evidence gate.  This is the
    # fail-closed check that prevents a stale synthetic manifest from reaching
    # a future physical run.
    evidence.verify_policy_tree(root, manifest)
    run_plan = interop.build_run_plan(
        root,
        protocol=protocol,
        scene=scene,
        target=target,
        runtime_launcher=runtime_launcher,
        output_root=output_root,
    )
    body = {
        "protocol": PROTOCOL,
        "source_document": SOURCE_DOCUMENT,
        "adapter_revision": ADAPTER_REVISION,
        "upstream_revision": external.ASPIRE_UPSTREAM_REVISION,
        "policy_manifest": manifest,
        "run_plan": run_plan,
        "task": task,
        "host_mapping": _host_mapping(),
        "required_evidence": list(REQUIRED_EVIDENCE),
        "score_boundary": dict(SCORE_BOUNDARY),
    }
    body["binding_sha256"] = digest(body)
    return body


def validate_binding(binding: dict[str, Any]) -> bool:
    need(type(binding) is dict, "binding must be an object")
    recorded = binding.get("binding_sha256")
    body = dict(binding)
    body.pop("binding_sha256", None)
    need(recorded == digest(body), "binding digest drift")
    need(binding.get("protocol") == PROTOCOL, "binding protocol drift")
    need(binding.get("upstream_revision") == external.ASPIRE_UPSTREAM_REVISION,
         "ASPIRE upstream revision drift")
    external.validate_manifest(binding.get("policy_manifest"))
    interop.validate_run_plan(binding.get("run_plan"))
    validate_task(binding.get("task"))
    need(binding.get("host_mapping") == _host_mapping(), "host mapping drift")
    need(binding.get("required_evidence") == list(REQUIRED_EVIDENCE),
         "required evidence drift")
    need(binding.get("score_boundary") == SCORE_BOUNDARY,
         "score boundary drift")
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--contract", action="store_true")
    mode.add_argument("--bind", action="store_true")
    parser.add_argument("--policy", type=Path)
    parser.add_argument("--output-root", type=Path)
    parser.add_argument("--runtime-launcher")
    parser.add_argument("--scene", default="libero")
    parser.add_argument("--target", default="spatial-task0")
    parser.add_argument("--protocol", choices=interop.RUN_PROTOCOLS, default="direct")
    parser.add_argument("--suite", default="libero_spatial")
    parser.add_argument("--task-id", type=int, default=0)
    parser.add_argument("--seed-index", type=int, default=0)
    parser.add_argument("--init-state-id", type=int, default=0)
    parser.add_argument("--policy-id", default="aspire-policy")
    parser.add_argument("--requested-key", action="append", dest="requested_keys")
    parser.add_argument("--available-key", action="append", dest="available_keys")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.contract:
        print(json.dumps({
            "protocol": PROTOCOL,
            "upstream_revision": external.ASPIRE_UPSTREAM_REVISION,
            "score_boundary": SCORE_BOUNDARY,
            "required_evidence": list(REQUIRED_EVIDENCE),
            "host_mapping": _host_mapping(),
        }, indent=2, sort_keys=True))
        return
    required = ((args.policy, "--policy"), (args.output_root, "--output-root"),
                (args.runtime_launcher, "--runtime-launcher"), (args.out, "--out"))
    for value, name in required:
        if value is None:
            parser.error(f"--bind requires {name}")
    requested = args.requested_keys or ["exam/instruction", "exam/frame", "view/front/rgb"]
    available = args.available_keys if args.available_keys is not None else list(requested)
    binding = build_binding(
        policy_root=args.policy,
        output_root=args.output_root,
        scene=args.scene,
        target=args.target,
        runtime_launcher=args.runtime_launcher,
        protocol=args.protocol,
        task={
            "suite": args.suite,
            "task_id": args.task_id,
            "seed_index": args.seed_index,
            "init_state_id": args.init_state_id,
            "sealed_holdout_touched": False,
        },
        policy_id=args.policy_id,
        requested_keys=requested,
        available_keys=available,
    )
    validate_binding(binding)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(encode(binding) + b"\n")
    print(json.dumps({"status": "passed", "binding_sha256": binding["binding_sha256"],
                      "physical_trials": 0, "model_scores": 0,
                      "native_vla_leaderboard": False, "out": str(args.out)},
                     sort_keys=True))


if __name__ == "__main__":
    main()

