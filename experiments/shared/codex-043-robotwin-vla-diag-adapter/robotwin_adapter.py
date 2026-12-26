"""Fail-closed RoboTwin 2.0 adapter and run-plan contract.

This is the bridge between the official RoboTwin/XPolicyLab episode protocol
and VLA-Diag's evaluator-owned process card.  It does not import RoboTwin,
launch SAPIEN, or treat the official ``eval_success`` flag as our final score.
"""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Mapping

SCHEMA_VERSION = "vla-diag-robotwin-adapter-v1"
PROTOCOL = SCHEMA_VERSION
SUPPORTED_TASK_CONFIGS = frozenset({"demo_clean", "demo_randomized"})
SUPPORTED_PROTOCOLS = frozenset({"ws", "legacy_tcp"})
SEALED_SUITE = "libero_object"
SEALED_TASK_IDS = frozenset({7, 8, 9})
REQUIRED_GATES = (
    "source_revision_verified",
    "observation_action_contract_verified",
    "independent_checker_verified",
    "strict_relaxed_weak_success_verified",
    "perturbation_replay_verified",
    "cpu_or_no_render_replay_verified",
)


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def digest(value: Any) -> str:
    return sha256(value if isinstance(value, bytes) else canonical_bytes(value)).hexdigest()


def need(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def _text(value: Any, name: str) -> None:
    need(isinstance(value, str) and value and "\x00" not in value, name)


def _sha(value: Any, name: str) -> None:
    need(isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value), name)


def build_run_plan(
    *,
    robotwin_root: str | Path,
    task_slug: str,
    task_config: str = "demo_clean",
    policy_name: str = "vla_diag_policy",
    host: str = "127.0.0.1",
    port: int = 8800,
    protocol: str = "ws",
    device_id: int = 0,
    test_num: int = 1,
    seed: int = 0,
    source_revision: str,
    xpolicylab_revision: str,
    source_preflight: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Create the official RoboTwin launch shape without executing it."""
    root = str(Path(robotwin_root).resolve())
    _text(root, "robotwin_root invalid")
    _text(task_slug, "task_slug invalid")
    need(task_config in SUPPORTED_TASK_CONFIGS, "unsupported task_config")
    _text(policy_name, "policy_name invalid")
    _text(host, "host invalid")
    need(isinstance(port, int) and not isinstance(port, bool) and 1 <= port <= 65535, "invalid port")
    need(protocol in SUPPORTED_PROTOCOLS, "unsupported policy protocol")
    need(isinstance(device_id, int) and device_id >= 0, "invalid device_id")
    need(isinstance(test_num, int) and test_num > 0, "invalid test_num")
    need(isinstance(seed, int) and seed >= 0, "invalid seed")
    _text(source_revision, "source_revision invalid")
    _text(xpolicylab_revision, "xpolicylab_revision invalid")
    if source_preflight is not None:
        need(isinstance(source_preflight, Mapping), "source_preflight must be an object")

    command = [
        "python", "scripts/eval_policy_xpolicylab.py",
        "--bench_name", "RoboTwin",
        "--task_name", task_slug,
        "--policy_name", policy_name,
        "--host", host,
        "--port", str(port),
        "--protocol", protocol,
        "--root_dir", root,
        "--device_id", str(device_id),
        "--task_config", task_config,
        "--test_num", str(test_num),
        "--seed", str(seed),
    ]
    body = {
        "schema_version": SCHEMA_VERSION,
        "protocol": PROTOCOL,
        "backend": "robotwin2_xpolicylab",
        "robotwin_root": root,
        "task_slug": task_slug,
        "task_config": task_config,
        "policy_name": policy_name,
        "policy_server": {"host": host, "port": port, "protocol": protocol},
        "device_id": device_id,
        "test_num": test_num,
        "seed": seed,
        "source_revision": source_revision,
        "xpolicylab_revision": xpolicylab_revision,
        "source_preflight": None if source_preflight is None else dict(source_preflight),
        "commands": {
            "official_eval": command,
            "independent_check": ["vla_diag_robotwin_check", "--run", "<run-dir>"],
            "replay": ["vla_diag_robotwin_replay", "--run", "<run-dir>", "--no-render"],
            "card": ["vla_diag_full_process_card.py", "--episodes", "<episodes.jsonl>", "--identity", "<identity.json>"],
        },
        "score_boundary": {
            "official_eval_success_imported": False,
            "native_vla_leaderboard": False,
            "external_score_claimed": False,
        },
        "required_gates": list(REQUIRED_GATES),
    }
    body["run_plan_sha256"] = digest(body)
    return body


def validate_run_plan(plan: Mapping[str, Any]) -> bool:
    required = {
        "schema_version", "protocol", "backend", "robotwin_root", "task_slug", "task_config",
        "policy_name", "policy_server", "device_id", "test_num", "seed", "source_revision",
        "xpolicylab_revision", "source_preflight", "commands", "score_boundary", "required_gates",
        "run_plan_sha256",
    }
    need(isinstance(plan, Mapping) and set(plan) == required, "run plan fields drift")
    _need = need
    _need(plan["schema_version"] == SCHEMA_VERSION and plan["protocol"] == PROTOCOL, "protocol drift")
    _text(plan["task_slug"], "task_slug invalid")
    _need(plan["task_config"] in SUPPORTED_TASK_CONFIGS, "task_config invalid")
    _need(plan["policy_server"]["protocol"] in SUPPORTED_PROTOCOLS, "policy protocol invalid")
    _need(plan["policy_server"]["port"] >= 1, "policy port invalid")
    _need(plan["test_num"] > 0 and plan["seed"] >= 0, "run counts invalid")
    _need(plan["score_boundary"] == {
        "official_eval_success_imported": False,
        "native_vla_leaderboard": False,
        "external_score_claimed": False,
    }, "score boundary drift")
    _need(plan["required_gates"] == list(REQUIRED_GATES), "required gates drift")
    _need(isinstance(plan["commands"], Mapping), "commands missing")
    for name in ("official_eval", "independent_check", "replay", "card"):
        _need(isinstance(plan["commands"].get(name), list) and plan["commands"][name], f"command {name} missing")
    body = dict(plan)
    recorded = body.pop("run_plan_sha256")
    _sha(recorded, "run_plan_sha256")
    _need(recorded == digest(body), "run plan digest drift")
    return True



def validate_source_preflight_receipt(receipt: Mapping[str, Any]) -> bool:
    required = {
        "schema_version", "checked_at", "host", "robotwin_root", "source_revision",
        "xpolicylab_revision", "source_files", "assets", "run_plan", "admission",
        "receipt_sha256",
    }
    need(isinstance(receipt, Mapping) and set(receipt) == required, "preflight receipt fields drift")
    need(receipt["schema_version"] == "vla-diag-robotwin-source-preflight-v1", "preflight protocol drift")
    for field in ("checked_at", "host", "robotwin_root", "source_revision", "xpolicylab_revision"):
        _text(receipt[field], f"preflight.{field} invalid")
    need(isinstance(receipt["source_files"], Mapping), "source_files missing")
    need(receipt["source_files"]["task_env_files"] == {"present": 50, "expected": 50},
         "task env file census is incomplete")
    need(receipt["source_files"]["task_instruction_files"] == {"present": 50, "expected": 50},
         "task instruction census is incomplete")
    assets = receipt["assets"]
    need(isinstance(assets, Mapping) and isinstance(assets.get("ready"), bool), "assets receipt invalid")
    need(isinstance(assets.get("missing"), list), "assets missing list invalid")
    validate_run_plan(receipt["run_plan"])
    admission = receipt["admission"]
    need(isinstance(admission, Mapping), "admission missing")
    need(admission.get("source_preflight_passed") is True, "source preflight did not pass")
    need(admission.get("physical_run_admitted") is False, "physical run was prematurely admitted")
    need(admission.get("official_eval_success_imported") is False, "official score boundary drift")
    body = dict(receipt)
    recorded = body.pop("receipt_sha256")
    _sha(recorded, "receipt_sha256")
    need(recorded == digest(body), "preflight receipt digest drift")
    return True

def validate_episode_receipt(receipt: Mapping[str, Any]) -> bool:
    """Validate the boundary between official output and VLA-Diag evidence."""
    required = {
        "episode_id", "task_slug", "task_config", "seed", "official_eval_success",
        "official_step_count", "action_contract", "trace_sha256", "checker_sha256",
        "replay_sha256", "diagnostic_card_episode", "official_score_imported",
    }
    need(isinstance(receipt, Mapping) and set(receipt) == required, "episode receipt fields drift")
    _text(receipt["episode_id"], "episode_id invalid")
    _text(receipt["task_slug"], "task_slug invalid")
    need(receipt["task_config"] in SUPPORTED_TASK_CONFIGS, "task_config invalid")
    need(isinstance(receipt["seed"], int) and receipt["seed"] >= 0, "seed invalid")
    need(isinstance(receipt["official_eval_success"], bool), "official_eval_success invalid")
    need(isinstance(receipt["official_step_count"], int) and receipt["official_step_count"] >= 0,
         "official_step_count invalid")
    action = receipt["action_contract"]
    need(isinstance(action, Mapping) and set(action) == {"type", "dimension", "finite", "bounded"},
         "action_contract fields drift")
    need(action["type"] in {"qpos", "ee"}, "action type invalid")
    need(isinstance(action["dimension"], int) and action["dimension"] > 0, "action dimension invalid")
    need(isinstance(action["finite"], bool) and isinstance(action["bounded"], bool), "action flags invalid")
    for field in ("trace_sha256", "checker_sha256", "replay_sha256"):
        _sha(receipt[field], field)
    need(isinstance(receipt["diagnostic_card_episode"], Mapping), "diagnostic card episode missing")
    need(receipt["official_score_imported"] is False, "official score cannot be imported")
    return True


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--contract", action="store_true")
    args = parser.parse_args()
    if args.contract:
        print(json.dumps({
            "schema_version": SCHEMA_VERSION,
            "backend": "robotwin2_xpolicylab",
            "task_configs": sorted(SUPPORTED_TASK_CONFIGS),
            "protocols": sorted(SUPPORTED_PROTOCOLS),
            "required_gates": list(REQUIRED_GATES),
            "score_boundary": {"official_eval_success_imported": False, "native_vla_leaderboard": False},
        }, indent=2))

