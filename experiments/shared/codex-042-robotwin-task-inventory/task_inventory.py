"""Validate the versioned RoboTwin task-extension inventory.

The inventory is deliberately score-free. It records the external task catalog
that we intend to adapt, but a task cannot enter VLA-Diag results until the
host adapter, perturbation injector, independent checker, and replay gate pass.
"""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Mapping

SCHEMA_VERSION = "vla-diag-task-extension-manifest-v1"
INVENTORY_ID = "robotwin2-task-inventory-v1"
OFFICIAL_TASK_COUNT = 50
OFFICIAL_PAGE_SHA256 = "3c29c033d13b5aa429afe4743e46d8055e12fe612f067d0c07f65226efb536e3"
SEALED_SUITE = "libero_object"
SEALED_TASK_IDS = (7, 8, 9)


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def digest(value: Any) -> str:
    return sha256(value if isinstance(value, bytes) else canonical_bytes(value)).hexdigest()


def need(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def validate_inventory(manifest: Mapping[str, Any]) -> bool:
    required = {"schema_version", "inventory_id", "source", "policy", "gates", "tasks", "sealed_holdout"}
    need(isinstance(manifest, Mapping) and set(manifest) == required, "inventory fields drift")
    need(manifest["schema_version"] == SCHEMA_VERSION, "schema version drift")
    need(manifest["inventory_id"] == INVENTORY_ID, "inventory id drift")

    source = manifest["source"]
    need(isinstance(source, Mapping) and set(source) == {
        "official_page", "official_page_sha256", "checked_at", "task_count"
    }, "source fields drift")
    need(source["official_page"].startswith("https://"), "source URL is not HTTPS")
    need(source["official_page_sha256"] == OFFICIAL_PAGE_SHA256, "official page digest drift")
    need(source["task_count"] == OFFICIAL_TASK_COUNT, "official task count drift")
    need(isinstance(source["checked_at"], str) and source["checked_at"], "checked_at missing")

    policy = manifest["policy"]
    need(isinstance(policy, Mapping) and set(policy) == {
        "status", "scores_eligible", "adapter_required", "checker_required", "replay_required",
        "native_vla_leaderboard"
    }, "policy fields drift")
    need(policy["status"] == "inventory_only", "inventory must be score-free")
    need(policy["scores_eligible"] is False and policy["native_vla_leaderboard"] is False,
         "inventory cannot enter a leaderboard")
    need(all(policy[name] is True for name in ("adapter_required", "checker_required", "replay_required")),
         "missing admission gate")

    gates = manifest["gates"]
    need(isinstance(gates, list) and gates and len(gates) == len(set(gates)), "invalid gates")
    required_gates = {
        "source_revision_or_page_digest",
        "observation_action_contract",
        "independent_success_checker",
        "strict_relaxed_weak_success",
        "perturbation_replay",
        "cpu_or_no_render_replay",
    }
    need(required_gates <= set(gates), "missing task-extension gate")

    tasks = manifest["tasks"]
    need(isinstance(tasks, list) and len(tasks) == OFFICIAL_TASK_COUNT, "task count drift")
    ids = []
    core_count = 0
    for index, task in enumerate(tasks):
        need(isinstance(task, Mapping) and set(task) == {
            "task_id", "official_slug", "official_path", "display_name", "probe_family",
            "candidate_tier", "adapter_status", "score_status"
        }, f"task[{index}] fields drift")
        for field in ("task_id", "official_slug", "official_path", "display_name", "probe_family"):
            need(isinstance(task[field], str) and task[field], f"task[{index}].{field} invalid")
        need(task["task_id"] == f"robotwin2::{task['official_slug']}", f"task[{index}] id drift")
        need(task["official_path"].endswith(f"/{task['official_slug']}.html"), f"task[{index}] URL drift")
        need(task["candidate_tier"] in {"core_extension_candidate", "full_inventory_candidate"},
             f"task[{index}] tier invalid")
        need(task["adapter_status"] == "not_implemented", f"task[{index}] prematurely admitted")
        need(task["score_status"] == "not_run", f"task[{index}] has a score")
        ids.append(task["task_id"])
        core_count += task["candidate_tier"] == "core_extension_candidate"
    need(len(ids) == len(set(ids)), "duplicate task ids")
    need(core_count == 12, "core extension candidate count drift")

    sealed = manifest["sealed_holdout"]
    need(isinstance(sealed, Mapping) and set(sealed) == {"suite", "task_ids", "touched"},
         "sealed_holdout fields drift")
    need(sealed["suite"] == SEALED_SUITE and sealed["task_ids"] == list(SEALED_TASK_IDS),
         "sealed holdout identity drift")
    need(sealed["touched"] is False, "sealed holdout was touched")
    return True


def load_and_validate(path: str | Path) -> dict[str, Any]:
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    validate_inventory(value)
    return value


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    value = load_and_validate(args.manifest)
    print(json.dumps({"status": "passed", "tasks": len(value["tasks"]), "inventory_id": value["inventory_id"]}))
