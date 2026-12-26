"""Build shell-free RoboRSIBench batch commands from the canonical plan.

The official CLI is used only as an execution front-end.  The generated
commands do not import the official score and do not make a Playground row
score-eligible.  VLA-Diag still owns host-side perturbations, physical checks,
timing, replay, denominators, and Diagnostic Cards.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from canonical_task_manifest import (
    EXPERIMENT,
    PROTOCOLS,
    SCENES,
    SCORE_BOUNDARY,
    build_registry,
    digest,
    validate_registry,
)

COMMAND_EXPERIMENT = "codex-077-rua-roborsibench-aspire-batch-cli-v1"


class CommandPlanError(ValueError):
    """Raised for unsafe or inconsistent CLI command plans."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise CommandPlanError(message)


def _safe_path(path: Path, field: str) -> str:
    value = str(path)
    _need(value and not any(ch in value for ch in "\r\n\x00"), f"unsafe {field}")
    return value


def _base(binary: str) -> list[str]:
    _need(binary and not any(ch in binary for ch in "\r\n\x00"), "unsafe binary")
    return [binary]


def build_group_commands(*, binary: str, protocol: str, scene: str,
                         policy_root: Path, runtime_launcher: Path,
                         output_root: Path) -> dict[str, Any]:
    _need(protocol in PROTOCOLS, f"unsupported protocol: {protocol}")
    _need(scene in SCENES, f"unsupported scene: {scene}")
    policy = _safe_path(policy_root, "policy_root")
    launcher = _safe_path(runtime_launcher, "runtime_launcher")
    output = _safe_path(output_root, "output_root")
    run_dir = output_root / protocol / scene
    plan = _base(binary) + ["plan", "--protocol", protocol, "--scene", scene, "--include-task-graph"]
    run = _base(binary) + [
        "run", "--protocol", protocol, "--scene", scene,
        "--policy", policy, "--runtime-launcher", launcher,
        "--output", output,
    ]
    inspect = _base(binary) + ["inspect", _safe_path(run_dir, "inspect_dir")]
    return {
        "protocol": protocol,
        "scene": scene,
        "plan": plan,
        "run": run,
        "inspect": inspect,
        "output_dir": str(run_dir),
        "score_boundary": dict(SCORE_BOUNDARY),
    }


def build_batch_receipt(*, policy_root: Path, runtime_launcher: Path,
                        output_root: Path, binary: str = "roborsibench") -> dict[str, Any]:
    registry = build_registry()
    validate_registry(registry)
    groups = [
        build_group_commands(
            binary=binary, protocol=protocol, scene=scene,
            policy_root=policy_root, runtime_launcher=runtime_launcher,
            output_root=output_root,
        )
        for protocol in PROTOCOLS for scene in SCENES
    ]
    body: dict[str, Any] = {
        "protocol": COMMAND_EXPERIMENT,
        "experiment": EXPERIMENT,
        "registry_sha256": registry["registry_sha256"],
        "groups": groups,
        "group_count": len(groups),
        "execution_started": False,
        "physical_trials": 0,
        "model_scores": 0,
        "official_score_imported": False,
        "native_vla_leaderboard": False,
        "sealed_holdout_touched": False,
        "next_gate": [
            "trusted policy bundle and Codex 049 preflight",
            "manual SAM3/Contact-GraspNet health receipt",
            "host-owned condition injection",
            "RoboRSIBench plan/run/inspect execution",
            "Codex 064 evidence gate",
            "independent VLA-Diag checker and CPU/no-render replay",
        ],
    }
    body["receipt_sha256"] = digest(body)
    return body


def validate_batch_receipt(receipt: Mapping[str, Any], *, check_digest: bool = True) -> bool:
    _need(receipt.get("protocol") == COMMAND_EXPERIMENT, "command protocol drift")
    _need(receipt.get("experiment") == EXPERIMENT, "experiment drift")
    groups = receipt.get("groups")
    _need(isinstance(groups, list) and len(groups) == 9, "expected 9 protocol/scene groups")
    observed = {(row.get("protocol"), row.get("scene")) for row in groups}
    _need(observed == {(protocol, scene) for protocol in PROTOCOLS for scene in SCENES},
          "protocol/scene coverage drift")
    _need(receipt.get("execution_started") is False, "receipt cannot claim execution")
    _need(receipt.get("physical_trials") == 0, "physical trial boundary drift")
    _need(receipt.get("model_scores") == 0, "model score boundary drift")
    _need(receipt.get("official_score_imported") is False, "official score imported")
    _need(receipt.get("sealed_holdout_touched") is False, "sealed holdout touched")
    for row in groups:
        for key in ("plan", "run", "inspect"):
            _need(isinstance(row.get(key), list) and row[key], f"missing {key} command")
        _need(row["plan"][0] == row["run"][0] == row["inspect"][0], "binary drift")
        _need(row["run"][1] == "run" and "--policy" in row["run"], "run command drift")
    if check_digest:
        expected = digest({key: value for key, value in receipt.items() if key != "receipt_sha256"})
        _need(receipt.get("receipt_sha256") == expected, "receipt digest drift")
    return True


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy-root", type=Path, required=True)
    parser.add_argument("--runtime-launcher", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--binary", default="roborsibench")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    receipt = build_batch_receipt(
        policy_root=args.policy_root,
        runtime_launcher=args.runtime_launcher,
        output_root=args.output_root,
        binary=args.binary,
    )
    validate_batch_receipt(receipt)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(receipt, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": "planned_only",
        "group_count": receipt["group_count"],
        "execution_started": receipt["execution_started"],
        "receipt_sha256": receipt["receipt_sha256"],
        "out": str(args.out),
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
