"""Compile a score-free RoboRSIBench/ASPIRE tri-protocol RUA plan.

The mature RoboRSIBench interface exposes three different experience regimes:
Zero-shot from baseline, Direct practice on the same target, and Transfer from
a registered dependency DAG.  This compiler turns those regimes into matched
VLA-Diag rows without starting a worker or importing an official score.

The output is a plan/admission artifact only.  A row becomes score-eligible only
after the real ASPIRE run, host-owned perturbation receipt, Codex 064 evidence
gate, independent physical checker, and CPU/no-render replay all pass.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

PROTOCOL = "vla-diag-rua-roborsibench-tri-protocol-admission-v1"
EXPERIMENT = "codex-075-rua-roborsibench-tri-protocol-admission"
PROTOCOLS = ("zero-shot", "direct", "transfer")
PHASES = ("playground", "exam")
DEFAULT_CONDITIONS = ("clean", "vision_occlusion")
SCORE_BOUNDARY = {
    "physical_trials": 0,
    "model_scores": 0,
    "official_score_imported": False,
    "native_vla_leaderboard": False,
}
SEALED_LIBERO_OBJECT_TASKS = frozenset({7, 8, 9})

# This is a candidate smoke task from the documented RoboRSIBench DAG.  It is
# deliberately a plan default, not a claimed completed task or result.
DEFAULT_TASKS = (
    {
        "task_id": "supermarket:B1",
        "scene": "supermarket",
        "target": "B1",
        "depends_on": ("A1", "A2"),
    },
)


class AdmissionError(ValueError):
    """Raised for an invalid or leaky tri-protocol plan."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise AdmissionError(message)


def _canonical(value: Any) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, allow_nan=False, sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def digest(value: Any) -> str:
    return sha256(_canonical(value)).hexdigest()


def _token(value: Any, field: str) -> str:
    _need(isinstance(value, str) and value and value == value.strip(),
          f"{field} must be a non-empty string")
    _need(all(ch.isalnum() or ch in "_-:" for ch in value),
          f"{field} contains an unsafe character")
    return value


def _slug(value: str) -> str:
    return value.replace(":", "-").replace("_", "-")


def _sealed_guard(task: Mapping[str, Any]) -> None:
    suite = task.get("suite")
    target = task.get("target")
    if suite == "libero_object":
        try:
            numeric = int(target)
        except (TypeError, ValueError):
            numeric = None
        if numeric in SEALED_LIBERO_OBJECT_TASKS:
            raise AdmissionError(
                "libero_object task 7-9 is permanently sealed and cannot enter a plan"
            )


def normalize_tasks(tasks: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    _need(isinstance(tasks, Sequence) and not isinstance(tasks, (str, bytes)),
          "tasks must be a sequence")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, raw in enumerate(tasks):
        _need(isinstance(raw, Mapping), f"tasks[{index}] must be an object")
        task = dict(raw)
        task_id = _token(task.get("task_id"), f"tasks[{index}].task_id")
        _need(task_id not in seen, f"duplicate task_id: {task_id}")
        seen.add(task_id)
        scene = _token(task.get("scene"), f"tasks[{index}].scene")
        target = _token(task.get("target"), f"tasks[{index}].target")
        depends_on = task.get("depends_on", ())
        _need(isinstance(depends_on, Sequence) and not isinstance(depends_on, (str, bytes)),
              f"tasks[{index}].depends_on must be a sequence")
        parents: list[str] = []
        for parent in depends_on:
            parent_token = _token(parent, f"tasks[{index}].depends_on")
            _need(parent_token != target, f"task {task_id} depends on itself")
            _need(parent_token not in parents, f"task {task_id} repeats dependency {parent_token}")
            parents.append(parent_token)
        _sealed_guard(task)
        normalized.append({
            "task_id": task_id,
            "scene": scene,
            "target": target,
            "depends_on": parents,
            **({"suite": _token(task["suite"], f"tasks[{index}].suite")} if "suite" in task else {}),
            **({"recipe_sha256": _token(task["recipe_sha256"], f"tasks[{index}].recipe_sha256")} if "recipe_sha256" in task else {}),
        })
    _need(bool(normalized), "at least one task is required")
    return normalized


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


def _required_exam_artifacts() -> list[str]:
    return [
        "plan", "model_usage", "run_trace", "timing", "independent_checker",
        "strict", "strict20", "relaxed", "weak_success", "cpu_no_render_replay",
    ]


def _required_playground_artifacts() -> list[str]:
    return ["plan", "model_usage", "run_trace", "playground_receipt"]


def _row_id(protocol: str, phase: str, task_id: str, seed: int, condition: str) -> str:
    return f"aspire-{protocol}-{phase}-{_slug(task_id)}-s{seed}-{condition}"


def _append_playground(rows: list[dict[str, Any]], *, protocol: str,
                       task_id: str, scene: str, target: str, seed: int,
                       target_task_id: str | None = None,
                       source_dependency: str | None = None) -> str:
    run_id = _row_id(protocol, "playground", task_id, seed, "clean")
    row: dict[str, Any] = {
        "run_id": run_id,
        "protocol": protocol,
        "phase": "playground",
        "task_id": task_id,
        "scene": scene,
        "target": target,
        "seed": seed,
        "condition": "clean",
        "condition_hidden": False,
        "paired_clean_id": None,
        "source_playground_ids": [],
        "input_version": "baseline",
        "reset_allowed": True,
        "skill_write_allowed": True,
        "score_eligible": False,
        "status": "planned",
        "required_artifacts": _required_playground_artifacts(),
    }
    if target_task_id is not None:
        row["target_task_id"] = target_task_id
    if source_dependency is not None:
        row["source_dependency"] = source_dependency
    rows.append(row)
    return run_id


def compile_matrix(*, tasks: Sequence[Mapping[str, Any]] = DEFAULT_TASKS,
                    seeds: Sequence[int] = (0, 1),
                    conditions: Sequence[str] = DEFAULT_CONDITIONS) -> dict[str, Any]:
    tasks_n = normalize_tasks(tasks)
    seeds_n = _normalize_seeds(seeds)
    conditions_n = _normalize_conditions(conditions)
    rows: list[dict[str, Any]] = []

    for task in tasks_n:
        task_id = task["task_id"]
        scene = task["scene"]
        target = task["target"]
        parents = task["depends_on"]
        for seed in seeds_n:
            # Zero-shot has no practice node and must start from baseline.
            for condition in conditions_n:
                run_id = _row_id("zero-shot", "exam", task_id, seed, condition)
                rows.append({
                    "run_id": run_id,
                    "protocol": "zero-shot",
                    "phase": "exam",
                    "task_id": task_id,
                    "scene": scene,
                    "target": target,
                    "seed": seed,
                    "condition": condition,
                    "condition_hidden": condition != "clean",
                    "paired_clean_id": None,
                    "source_playground_ids": [],
                    "input_version": "baseline",
                    "reset_allowed": False,
                    "skill_write_allowed": False,
                    "score_eligible": True,
                    "status": "planned",
                    "required_artifacts": _required_exam_artifacts(),
                })

            direct_practice_seed = 10000 + seed
            direct_pg = _append_playground(
                rows, protocol="direct", task_id=task_id, scene=scene,
                target=target, seed=direct_practice_seed,
            )
            for condition in conditions_n:
                run_id = _row_id("direct", "exam", task_id, seed, condition)
                rows.append({
                    "run_id": run_id,
                    "protocol": "direct",
                    "phase": "exam",
                    "task_id": task_id,
                    "scene": scene,
                    "target": target,
                    "seed": seed,
                    "practice_seed": direct_practice_seed,
                    "condition": condition,
                    "condition_hidden": condition != "clean",
                    "paired_clean_id": None,
                    "source_playground_ids": [direct_pg],
                    "input_version": f"playground:{direct_pg}",
                    "reset_allowed": False,
                    "skill_write_allowed": False,
                    "score_eligible": True,
                    "status": "planned",
                    "required_artifacts": _required_exam_artifacts(),
                })

            transfer_practice_seed = 20000 + seed
            transfer_pgs: list[str] = []
            for parent in parents:
                transfer_pgs.append(_append_playground(
                    rows,
                    protocol="transfer",
                    task_id=f"{task_id}::ancestor::{parent}",
                    scene=scene,
                    target=parent,
                    seed=transfer_practice_seed,
                    target_task_id=task_id,
                    source_dependency=parent,
                ))
            _need(bool(transfer_pgs), f"transfer task {task_id} must declare dependencies")
            for condition in conditions_n:
                run_id = _row_id("transfer", "exam", task_id, seed, condition)
                rows.append({
                    "run_id": run_id,
                    "protocol": "transfer",
                    "phase": "exam",
                    "task_id": task_id,
                    "scene": scene,
                    "target": target,
                    "seed": seed,
                    "practice_seed": transfer_practice_seed,
                    "condition": condition,
                    "condition_hidden": condition != "clean",
                    "paired_clean_id": None,
                    "source_playground_ids": transfer_pgs,
                    "input_version": "frozen-dag-ancestors",
                    "depends_on": list(parents),
                    "reset_allowed": False,
                    "skill_write_allowed": False,
                    "score_eligible": True,
                    "status": "planned",
                    "required_artifacts": _required_exam_artifacts(),
                })

    # Pair every perturbed row to the same protocol/task/seed clean row.
    clean_ids = {
        (row["protocol"], row["task_id"], row["seed"]): row["run_id"]
        for row in rows
        if row["phase"] == "exam" and row["condition"] == "clean"
    }
    for row in rows:
        if row["phase"] == "exam":
            row["paired_clean_id"] = clean_ids[(row["protocol"], row["task_id"], row["seed"])]

    body: dict[str, Any] = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "schema_version": "tri-protocol-v1",
        "protocols": list(PROTOCOLS),
        "tasks": tasks_n,
        "seeds": seeds_n,
        "conditions": conditions_n,
        "rows": rows,
        "row_count": len(rows),
        "protocol_counts": {protocol: sum(row["protocol"] == protocol for row in rows) for protocol in PROTOCOLS},
        "phase_counts": {phase: sum(row["phase"] == phase for row in rows) for phase in PHASES},
        "score_boundary": dict(SCORE_BOUNDARY),
        "physical_trials": 0,
        "official_score_imported": False,
    }
    validate_matrix(body, check_digest=False)
    body["matrix_sha256"] = digest(body)
    return body


def validate_matrix(matrix: Mapping[str, Any], *, check_digest: bool = True) -> bool:
    _need(matrix.get("protocol") == PROTOCOL, "matrix protocol drift")
    _need(matrix.get("experiment") == EXPERIMENT, "matrix experiment drift")
    _need(tuple(matrix.get("protocols", ())) == PROTOCOLS, "protocol order/set drift")
    _need(matrix.get("score_boundary") == SCORE_BOUNDARY, "score boundary drift")
    _need(matrix.get("physical_trials") == 0, "physical trials must remain zero")
    _need(matrix.get("official_score_imported") is False, "official score import is forbidden")
    tasks = normalize_tasks(matrix.get("tasks", ()))
    seeds = _normalize_seeds(matrix.get("seeds", ()))
    conditions = _normalize_conditions(matrix.get("conditions", ()))
    rows = matrix.get("rows")
    _need(isinstance(rows, list), "rows must be a list")
    _need(matrix.get("row_count") == len(rows), "row_count drift")
    expected_counts = {protocol: 0 for protocol in PROTOCOLS}
    expected_phases = {phase: 0 for phase in PHASES}
    by_id: dict[str, Mapping[str, Any]] = {}
    exam_by_key: dict[tuple[str, str, int], dict[str, Mapping[str, Any]]] = {}
    for index, row in enumerate(rows):
        _need(isinstance(row, Mapping), f"rows[{index}] must be an object")
        run_id = _token(row.get("run_id"), f"rows[{index}].run_id")
        _need(run_id not in by_id, f"duplicate run_id: {run_id}")
        by_id[run_id] = row
        protocol = row.get("protocol")
        phase = row.get("phase")
        _need(protocol in PROTOCOLS, f"rows[{index}] has invalid protocol")
        _need(phase in PHASES, f"rows[{index}] has invalid phase")
        _need(row.get("condition") in conditions, f"rows[{index}] has unknown condition")
        _need(row.get("seed") in seeds or phase == "playground", f"rows[{index}] has invalid seed")
        _need(row.get("reset_allowed") is (phase == "playground"), f"rows[{index}] reset policy drift")
        _need(row.get("skill_write_allowed") is (phase == "playground"), f"rows[{index}] skill policy drift")
        _need(row.get("score_eligible") is (phase == "exam"), f"rows[{index}] score eligibility drift")
        expected_counts[protocol] += 1
        expected_phases[phase] += 1
        if phase == "exam":
            key = (protocol, row["task_id"], row["seed"])
            _need(key not in exam_by_key or row["condition"] not in exam_by_key[key],
                  f"duplicate exam key/condition: {key}/{row['condition']}")
            exam_by_key.setdefault(key, {})[row["condition"]] = row
            _need(row.get("condition_hidden") is (row["condition"] != "clean"),
                  f"rows[{index}] condition visibility drift")
            paired = row.get("paired_clean_id")
            _need(isinstance(paired, str) and paired, f"rows[{index}] lacks clean pairing")
            if protocol == "zero-shot":
                _need(row.get("input_version") == "baseline", "zero-shot must start from baseline")
                _need(row.get("source_playground_ids") == [], "zero-shot cannot inherit a practice snapshot")
            elif protocol == "direct":
                sources = row.get("source_playground_ids")
                _need(isinstance(sources, list) and len(sources) == 1, "direct needs one same-task practice source")
                source = by_id.get(sources[0])
                _need(source is not None and source.get("phase") == "playground" and source.get("protocol") == "direct",
                      "direct source is not a Direct Playground row")
            else:
                sources = row.get("source_playground_ids")
                _need(isinstance(sources, list) and bool(sources), "transfer needs ancestor practice sources")
                for source_id in sources:
                    source = by_id.get(source_id)
                    _need(source is not None and source.get("phase") == "playground" and source.get("protocol") == "transfer",
                          "transfer source is not a Transfer Playground row")
                _need(row.get("depends_on"), "transfer exam lacks dependency declaration")
    for key, conditions_by_name in exam_by_key.items():
        _need("clean" in conditions_by_name, f"exam group lacks clean pair: {key}")
        clean_id = conditions_by_name["clean"]["run_id"]
        for condition, row in conditions_by_name.items():
            _need(row.get("paired_clean_id") == clean_id, f"clean pair drift for {key}/{condition}")
    _need(matrix.get("protocol_counts") == expected_counts, "protocol_counts drift")
    _need(matrix.get("phase_counts") == expected_phases, "phase_counts drift")
    if check_digest:
        observed = matrix.get("matrix_sha256")
        _need(isinstance(observed, str), "matrix_sha256 missing")
        body = {key: value for key, value in matrix.items() if key != "matrix_sha256"}
        _need(observed == digest(body), "matrix_sha256 drift")
    return True


def load_tasks(path: Path | None) -> list[dict[str, Any]]:
    if path is None:
        return [dict(task) for task in DEFAULT_TASKS]
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if isinstance(value, Mapping):
        value = value.get("tasks")
    _need(isinstance(value, list), "tasks file must contain a list or {tasks: list}")
    return [dict(item) for item in value]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tasks", type=Path)
    parser.add_argument("--seeds", type=int, nargs="+", default=[0, 1])
    parser.add_argument("--conditions", nargs="+", default=list(DEFAULT_CONDITIONS))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    matrix = compile_matrix(
        tasks=load_tasks(args.tasks), seeds=args.seeds, conditions=args.conditions,
    )
    validate_matrix(matrix)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(matrix, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": "planned",
        "row_count": matrix["row_count"],
        "protocol_counts": matrix["protocol_counts"],
        "matrix_sha256": matrix["matrix_sha256"],
        "out": str(args.out),
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
