"""Validate the score-free RoboDojo/EmbodiedEvo task inventory.

The inventory is a provenance and admission artifact, not an evaluation result.
It records the 42 public RoboDojo recipe names exported by the pinned
EmbodiedEvo source snapshot.  A task is not executable until an adapter,
independent physical checker, perturbation replay, and CPU/no-render replay are
all present.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

PROTOCOL = "vla-diag-rua-rsi-transfer-admission-v1"
EXPERIMENT = "codex-070-rua-rsi-transfer-admission"
SEALED_LIBERO_OBJECT_TASKS = frozenset({7, 8, 9})
REQUIRED_GATES = frozenset({
    "observation_action_contract",
    "independent_checker",
    "strict_relaxed_weak_definitions",
    "perturbation_replay",
    "cpu_no_render_replay",
})


class InventoryError(ValueError):
    pass


def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, allow_nan=False,
                      sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise InventoryError(message)


def _body_without_digest(inventory: Mapping[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in inventory.items()
            if key != "manifest_sha256"}


def validate_inventory(inventory: Mapping[str, Any]) -> bool:
    _need(inventory.get("schema") == "vla-diag-rsi-task-inventory-v1",
          "inventory schema drift")
    _need(inventory.get("protocol") == PROTOCOL, "protocol drift")
    _need(inventory.get("experiment") == EXPERIMENT, "experiment drift")
    source = inventory.get("source")
    _need(isinstance(source, Mapping), "source provenance is required")
    for field in ("repository", "source_commit", "recipe_repository",
                  "recipe_commit", "recipe_path", "recipe_license"):
        _need(isinstance(source.get(field), str) and source[field],
              f"source.{field} is required")
    tasks = inventory.get("tasks")
    _need(isinstance(tasks, list) and tasks, "tasks must be a non-empty list")
    _need(inventory.get("task_count") == len(tasks), "task_count mismatch")
    ids: set[str] = set()
    for row in tasks:
        _need(isinstance(row, Mapping), "task row must be an object")
        task_id = row.get("task_id")
        _need(isinstance(task_id, str) and task_id and task_id not in ids,
              "task IDs must be unique and non-empty")
        ids.add(task_id)
        _need(row.get("scene_family") == "RoboDojo", "unexpected scene family")
        _need(row.get("coverage_status") == "candidate",
              "inventory may not claim coverage")
        _need(row.get("adapter_status") == "not_implemented",
              "inventory may not claim an implemented adapter")
        _need(row.get("score_status") == "not_run",
              "inventory may not contain a score")
        gates = row.get("required_gates")
        _need(isinstance(gates, list) and REQUIRED_GATES <= set(gates),
              f"task {task_id} is missing admission gates")
        _need(isinstance(row.get("recipe_sha256"), str)
              and len(row["recipe_sha256"]) == 64,
              f"task {task_id} has no recipe digest")
    first_wave = inventory.get("first_wave")
    _need(isinstance(first_wave, Mapping), "first_wave planning block is required")
    _need(first_wave.get("status") == "planning_only",
          "first_wave must remain planning-only")
    _need(first_wave.get("task_count") == 12, "first_wave must contain 12 tasks")
    _need(isinstance(first_wave.get("tasks"), list)
          and len(first_wave["tasks"]) == 12
          and len(set(first_wave["tasks"])) == 12,
          "first_wave task IDs must be unique")
    task_ids = {row["task_id"] for row in tasks}
    _need(set(first_wave["tasks"]) <= task_ids,
          "first_wave contains an unknown task")
    for row in tasks:
        if row["task_id"] in first_wave["tasks"]:
            selection = row.get("first_wave")
            _need(isinstance(selection, Mapping)
                  and selection.get("status") == "planning_only",
                  f"first_wave task {row['task_id']} lacks planning metadata")
            _need(isinstance(selection.get("diagnostic_axes"), list)
                  and selection["diagnostic_axes"],
                  f"first_wave task {row['task_id']} lacks diagnostic axes")
            _need(isinstance(selection.get("paired_conditions"), list)
                  and "clean" in selection["paired_conditions"],
                  f"first_wave task {row['task_id']} lacks clean pairing")
    admission = inventory.get("admission")
    _need(isinstance(admission, Mapping), "admission boundary is required")
    _need(admission.get("status") == "catalog_only",
          "inventory must remain catalog-only")
    _need(admission.get("physical_trials") == 0,
          "catalog inventory cannot contain physical trials")
    _need(admission.get("model_scores") == 0,
          "catalog inventory cannot contain model scores")
    _need(admission.get("official_score_imported") is False,
          "official score import is forbidden")
    _need(admission.get("native_vla_leaderboard") is False,
          "catalog inventory cannot enter native leaderboard")
    _need(admission.get("sealed_libero_object_tasks") == [7, 8, 9],
          "sealed task boundary drift")
    expected = inventory.get("manifest_sha256")
    _need(isinstance(expected, str) and expected == digest(_body_without_digest(inventory)),
          "manifest_sha256 drift")
    return True


def load_inventory(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise InventoryError(f"cannot read inventory: {exc}") from exc
    _need(isinstance(value, dict), "inventory must be a JSON object")
    validate_inventory(value)
    return value


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    args = parser.parse_args(argv)
    inventory = load_inventory(args.path)
    print(json.dumps({
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "task_count": inventory["task_count"],
        "manifest_sha256": inventory["manifest_sha256"],
        "status": inventory["admission"]["status"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
