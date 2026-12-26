"""Canonical RoboRSIBench/ASPIRE task and protocol registry.

The public RoboRSIBench documentation defines a 30-task, three-scene catalog and
three experience protocols.  This module records that contract locally without
starting a policy, simulator, worker, or external model.  It is deliberately
separate from the VLA-Diag score pipeline: the registry only admits a row to a
future run plan; it never imports RoboRSIBench's official score.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

PROTOCOL = "vla-diag-rua-roborsibench-aspire-canonical-plan-v1"
EXPERIMENT = "codex-077-rua-roborsibench-aspire-canonical-plan"
SOURCE_URL = (
    "https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/"
    "policy-library/aspire/"
)
TASKS_URL = "https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/tasks/"
PROTOCOLS_URL = "https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/protocols/"
DOC_RETRIEVED_DATE = "2026-12-26"
PROTOCOLS = ("zero-shot", "direct", "transfer")
SCENES = ("supermarket", "kitchen", "lab")
TARGETS = ("A1", "A2", "A3", "A4", "A5", "B1", "B2", "B3", "C1", "C2")
TRANSFER_TARGETS = ("B1", "B2", "B3", "C1", "C2")
DEFAULT_SEEDS = (0, 1)
DEFAULT_CONDITIONS = ("clean", "vision_occlusion")
SCORE_BOUNDARY = {
    "physical_trials": 0,
    "model_scores": 0,
    "official_score_imported": False,
    "native_vla_leaderboard": False,
}
SEALED_LIBERO_OBJECT_TASKS = frozenset({7, 8, 9})

TASK_NAMES: dict[str, dict[str, str]] = {
    "supermarket": {
        "A1": "A_get_drink",
        "A2": "A_sort_drinks",
        "A3": "A_restock_shelf",
        "A4": "A_transfer_crate",
        "A5": "A_scan_checkout",
        "B1": "B_get_drink",
        "B2": "B_rotate_shelf_stock",
        "B3": "B_scan_inventory",
        "C1": "C_get_dated_product",
        "C2": "C_open_freezer_get_drink",
    },
    "kitchen": {
        "A1": "A_place_ingredient",
        "A2": "A_hang_mug",
        "A3": "A_retrieve_spice",
        "A4": "A_carry_pot",
        "A5": "A_pour_potato",
        "B1": "B_search_drawers",
        "B2": "B_swap_pots",
        "B3": "B_make_coffee",
        "C1": "C_fry_meat",
        "C2": "C_clear_dishes",
    },
    "lab": {
        "A1": "A_pick_designated_tube",
        "A2": "A_turn_tube_cap",
        "A3": "A_single_aspiration",
        "A4": "A_close_thermal_cycler",
        "A5": "A_set_thermal_mixer",
        "B1": "B_rearrange_tubes",
        "B2": "B_sample_tubes",
        "B3": "B_load_balanced_centrifuge",
        "C1": "C_process_and_balance",
        "C2": "C_transfer_cycler_to_centrifuge",
    },
}

# Direct parents from the RoboRSIBench task-graph documentation.  The runtime
# may recursively expand them; keeping the direct edges here lets the checker
# detect a task-graph drift before any policy is launched.
TRANSFER_PARENTS: dict[str, dict[str, tuple[str, ...]]] = {
    "supermarket": {
        "B1": ("A1", "A2"),
        "B2": ("A3",),
        "B3": ("A2", "A3", "A4", "A5"),
        "C1": ("B1", "B2"),
        "C2": ("B1", "B3"),
    },
    "kitchen": {
        "B1": ("A2", "A3", "A4"),
        "B2": ("A4", "A1"),
        "B3": ("A2", "A5"),
        "C1": ("B1", "B2", "B3"),
        "C2": ("B1", "B3"),
    },
    "lab": {
        "B1": ("A1",),
        "B2": ("A1", "A2", "A3"),
        "B3": ("A4", "A5"),
        "C1": ("B1", "B2", "B3"),
        "C2": ("B2", "B3"),
    },
}


class CanonicalPlanError(ValueError):
    """Raised when the public RoboRSIBench contract is violated."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise CanonicalPlanError(message)


def _canonical(value: Any) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, allow_nan=False, sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def digest(value: Any) -> str:
    return sha256(_canonical(value)).hexdigest()


def _token(value: Any, field: str) -> str:
    _need(isinstance(value, str) and value == value.strip() and value, f"{field} must be non-empty")
    _need(all(ch.isalnum() or ch in "_-:" for ch in value), f"{field} contains unsafe characters")
    return value


def build_task_catalog() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for scene in SCENES:
        for target in TARGETS:
            rows.append({
                "task_id": f"{scene}:{target}",
                "full_task_id": f"{scene}.{TASK_NAMES[scene][target]}",
                "scene": scene,
                "target": target,
                "depends_on": list(TRANSFER_PARENTS[scene].get(target, ())),
                "transfer_eligible": target in TRANSFER_TARGETS,
                "score_eligible": False,
                "source": TASKS_URL,
            })
    return rows


def _normalize_seeds(seeds: Sequence[int]) -> list[int]:
    values: list[int] = []
    for seed in seeds:
        _need(isinstance(seed, int) and not isinstance(seed, bool) and seed >= 0,
              "seeds must be non-negative integers")
        _need(seed not in values, f"duplicate seed: {seed}")
        values.append(seed)
    _need(bool(values), "at least one seed is required")
    return values


def _normalize_conditions(conditions: Sequence[str]) -> list[str]:
    values: list[str] = []
    for condition in conditions:
        token = _token(condition, "condition")
        _need(token not in values, f"duplicate condition: {token}")
        values.append(token)
    _need("clean" in values, "conditions must include clean")
    return values


def validate_task_catalog(tasks: Sequence[Mapping[str, Any]]) -> bool:
    _need(len(tasks) == 30, "RoboRSIBench catalog must contain 30 tasks")
    seen: set[str] = set()
    by_scene_target: set[tuple[str, str]] = set()
    for index, row in enumerate(tasks):
        _need(isinstance(row, Mapping), f"tasks[{index}] must be an object")
        task_id = _token(row.get("task_id"), f"tasks[{index}].task_id")
        _need(task_id not in seen, f"duplicate task_id: {task_id}")
        seen.add(task_id)
        scene = _token(row.get("scene"), f"tasks[{index}].scene")
        target = _token(row.get("target"), f"tasks[{index}].target")
        _need(scene in SCENES, f"unknown scene: {scene}")
        _need(target in TARGETS, f"unknown target: {target}")
        _need((scene, target) not in by_scene_target, f"duplicate scene/target: {scene}/{target}")
        by_scene_target.add((scene, target))
        _need(row.get("full_task_id") == f"{scene}.{TASK_NAMES[scene][target]}",
              f"full task id drift: {task_id}")
        parents = row.get("depends_on")
        _need(isinstance(parents, list), f"{task_id}.depends_on must be a list")
        expected = list(TRANSFER_PARENTS[scene].get(target, ()))
        _need(parents == expected, f"task graph drift: {task_id}")
        _need(all(parent in TARGETS and parent != target for parent in parents),
              f"invalid parent in {task_id}")
        _need(row.get("transfer_eligible") is (target in TRANSFER_TARGETS),
              f"transfer scope drift: {task_id}")
        _need(row.get("score_eligible") is False, f"catalog row cannot carry a score: {task_id}")
    _need(by_scene_target == {(scene, target) for scene in SCENES for target in TARGETS},
          "catalog does not cover 3 scenes x 10 targets")
    return True


def build_protocol_scope(tasks: Sequence[Mapping[str, Any]] | None = None,
                         seeds: Sequence[int] = DEFAULT_SEEDS) -> dict[str, Any]:
    catalog = list(tasks) if tasks is not None else build_task_catalog()
    validate_task_catalog(catalog)
    seed_list = _normalize_seeds(seeds)
    scope: dict[str, list[str]] = {protocol: [] for protocol in PROTOCOLS}
    for row in catalog:
        task_id = row["task_id"]
        scope["zero-shot"].append(task_id)
        scope["direct"].append(task_id)
        if row["transfer_eligible"]:
            scope["transfer"].append(task_id)
    expected_counts = {
        "zero-shot": len(scope["zero-shot"]) * len(seed_list),
        "direct": len(scope["direct"]) * len(seed_list),
        "transfer": len(scope["transfer"]) * len(seed_list),
    }
    return {
        "protocols": list(PROTOCOLS),
        "scenes": list(SCENES),
        "targets": list(TARGETS),
        "exam_seed_ids": seed_list,
        "scope": scope,
        "task_counts": {protocol: len(values) for protocol, values in scope.items()},
        "planned_exam_counts": expected_counts,
        "planned_exam_count_total": sum(expected_counts.values()),
        "official_protocol_scope": {
            "zero-shot": "all 30 tasks",
            "direct": "all 30 tasks",
            "transfer": "B1-B3 and C1-C2 in each scene (15 tasks)",
        },
    }


def build_registry(*, seeds: Sequence[int] = DEFAULT_SEEDS,
                   conditions: Sequence[str] = DEFAULT_CONDITIONS) -> dict[str, Any]:
    tasks = build_task_catalog()
    validate_task_catalog(tasks)
    seed_list = _normalize_seeds(seeds)
    condition_list = _normalize_conditions(conditions)
    scope = build_protocol_scope(tasks, seed_list)
    body: dict[str, Any] = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "schema_version": "aspire-canonical-plan-v1",
        "source": {
            "aspire_policy_docs": SOURCE_URL,
            "task_table_docs": TASKS_URL,
            "protocol_docs": PROTOCOLS_URL,
            "retrieved_date": DOC_RETRIEVED_DATE,
            "policy_entrypoint": "policy.py:Policy(BasePolicy)",
            "upstream_commit": "fa00f0ef2bc1d91d594b9aa502c22133c9f538f7",
            "required_policy_tree": [
                "policy.py", "upstream/", "aspire_runtime/", "prompts/", "ports.json",
            ],
            "required_service_ports": {"sam3": 8114, "contact_graspnet": 8115},
            "official_lifecycle": ["plan", "run", "inspect"],
        },
        "tasks": tasks,
        "scope": scope,
        "conditions": {
            "pilot": condition_list,
            "catalog": [
                "clean", "vision_occlusion", "language_paraphrase", "language_ambiguity",
                "proprio_dropout", "action_delay", "environment_intervention", "ood_unseen_object",
            ],
            "score_boundary": "All non-clean conditions require host-owned receipts and an independent VLA-Diag checker.",
        },
        "score_boundary": dict(SCORE_BOUNDARY),
        "physical_trials": 0,
        "model_scores": 0,
        "sealed_holdout_touched": False,
        "real_policy_bundle_present": False,
        "status": "protocol_planned_bundle_blocked",
    }
    body["registry_sha256"] = digest(body)
    return body


def validate_registry(registry: Mapping[str, Any], *, check_digest: bool = True) -> bool:
    _need(registry.get("protocol") == PROTOCOL, "protocol drift")
    _need(registry.get("experiment") == EXPERIMENT, "experiment drift")
    tasks = registry.get("tasks")
    _need(isinstance(tasks, list), "tasks missing")
    validate_task_catalog(tasks)
    _need(registry.get("scope", {}).get("task_counts") == {
        "zero-shot": 30, "direct": 30, "transfer": 15,
    }, "protocol task scope drift")
    _need(registry.get("scope", {}).get("planned_exam_counts") == {
        "zero-shot": 60, "direct": 60, "transfer": 30,
    }, "two-seed exam count drift")
    _need(registry.get("score_boundary") == SCORE_BOUNDARY, "score boundary drift")
    _need(registry.get("physical_trials") == 0, "physical trial boundary drift")
    _need(registry.get("model_scores") == 0, "model score boundary drift")
    _need(registry.get("official_score_imported") is None or registry.get("official_score_imported") is False,
          "official score imported")
    _need(registry.get("sealed_holdout_touched") is False, "sealed holdout touched")
    _need(registry.get("real_policy_bundle_present") is False,
          "registry cannot claim a bundle it did not verify")
    if check_digest:
        observed = registry.get("registry_sha256")
        _need(isinstance(observed, str), "registry_sha256 missing")
        body = {key: value for key, value in registry.items() if key != "registry_sha256"}
        _need(observed == digest(body), "registry digest drift")
    return True


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, nargs="+", default=list(DEFAULT_SEEDS))
    parser.add_argument("--conditions", nargs="+", default=list(DEFAULT_CONDITIONS))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    registry = build_registry(seeds=args.seeds, conditions=args.conditions)
    validate_registry(registry)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(registry, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "status": registry["status"],
        "task_count": len(registry["tasks"]),
        "planned_exam_counts": registry["scope"]["planned_exam_counts"],
        "planned_exam_count_total": registry["scope"]["planned_exam_count_total"],
        "registry_sha256": registry["registry_sha256"],
        "out": str(args.out),
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
