"""Compile the first-wave RUA/RSI evaluation matrix.

The matrix is score-free. It binds the 12-task RoboDojo candidate wave to
paired clean/perturbed Direct and Transfer Exam rows, while keeping Playground
rows development-only. A real worker and an independent VLA-Diag checker are
still required before any row can become a result.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
INVENTORY_DIR = ROOT / "codex-070-rua-rsi-transfer-admission"
_spec = importlib.util.spec_from_file_location("task_inventory", INVENTORY_DIR / "task_inventory.py")
if _spec is None or _spec.loader is None:
    raise ImportError("cannot load codex-070 task_inventory")
_inventory = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_inventory)

PROTOCOL = "vla-diag-rua-rsi-firstwave-matrix-v1"
EXPERIMENT = "codex-071-vla-diag-rsi-firstwave-matrix"
DEFAULT_CONDITIONS = (
    "clean", "language_paraphrase", "vision_occlusion", "proprio_dropout",
    "action_delay", "environment_intervention",
)
SCORE_BOUNDARY = {
    "physical_trials": 0,
    "model_scores": 0,
    "official_score_imported": False,
    "native_vla_leaderboard": False,
}


class MatrixError(ValueError):
    pass


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise MatrixError(message)


def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def _token(value: Any, field: str) -> str:
    _need(isinstance(value, str) and value and value == value.strip(),
          f"{field} must be a non-empty string")
    _need(all(ch.isalnum() or ch in "_-:" for ch in value),
          f"{field} contains an unsafe character")
    return value


def _load_inventory(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    _inventory.validate_inventory(value)
    return value


def _slug(task_id: str) -> str:
    return task_id.replace(":", "-").replace("_", "-")


def _row(*, task: Mapping[str, Any], seed: int, phase: str,
         condition: str, source_playground_id: str,
         source_exam_id: str | None, paired_clean_id: str | None) -> dict[str, Any]:
    task_id = str(task["task_id"])
    slug = _slug(task_id)
    if phase == "playground":
        run_id = f"rsi-pg-{slug}-s{seed}"
        return {
            "run_id": run_id,
            "phase": phase,
            "task_id": task_id,
            "task_name": task["task_name"],
            "recipe_sha256": task["recipe_sha256"],
            "seed": seed,
            "condition": "clean",
            "condition_hidden": False,
            "paired_clean_id": None,
            "source_playground_id": None,
            "source_exam_id": None,
            "reset_allowed": True,
            "skill_write_allowed": True,
            "score_eligible": False,
            "status": "planned",
            "required_artifacts": ["workspace", "event_log", "model_usage", "playground_receipt"],
        }
    prefix = "direct" if phase == "direct_exam" else "transfer"
    run_id = f"rsi-{prefix}-{slug}-s{seed}-{condition}"
    return {
        "run_id": run_id,
        "phase": phase,
        "task_id": task_id,
        "task_name": task["task_name"],
        "recipe_sha256": task["recipe_sha256"],
        "seed": seed,
        "condition": condition,
        "condition_hidden": condition != "clean",
        "paired_clean_id": paired_clean_id,
        "source_playground_id": source_playground_id,
        "source_exam_id": source_exam_id,
        "reset_allowed": False,
        "skill_write_allowed": False,
        "score_eligible": True,
        "status": "planned",
        "required_artifacts": [
            "fresh_workspace", "frozen_manifest", "event_log", "model_usage",
            "independent_checker", "strict", "strict20", "relaxed", "weak_success",
            "cpu_no_render_replay", "timing",
        ],
    }


def compile_matrix(*, inventory: Mapping[str, Any], seeds: Sequence[int] = (0, 1),
                    conditions: Sequence[str] = DEFAULT_CONDITIONS,
                    include_ood: bool = False,
                    ood_exposure_contract: bool = False) -> dict[str, Any]:
    _inventory.validate_inventory(inventory)
    first_wave = inventory["first_wave"]["tasks"]
    rows: list[dict[str, Any]] = []
    normalized_seeds = []
    for seed in seeds:
        _need(isinstance(seed, int) and not isinstance(seed, bool) and seed >= 0,
              "seeds must be non-negative integers")
        normalized_seeds.append(seed)
    _need(normalized_seeds and len(set(normalized_seeds)) == len(normalized_seeds),
          "seeds must be non-empty and unique")
    normalized_conditions = [_token(c, "condition") for c in conditions]
    _need(normalized_conditions and len(set(normalized_conditions)) == len(normalized_conditions),
          "conditions must be non-empty and unique")
    _need(normalized_conditions[0] == "clean", "clean must be the first condition")
    if include_ood:
        _need(ood_exposure_contract, "OOD rows require an exposure contract")
        if "ood_unseen_object" not in normalized_conditions:
            normalized_conditions.append("ood_unseen_object")
    task_lookup = {row["task_id"]: row for row in inventory["tasks"]}
    for task_id in first_wave:
        task = task_lookup[task_id]
        for seed in normalized_seeds:
            pg = _row(task=task, seed=seed, phase="playground", condition="clean",
                      source_playground_id="", source_exam_id=None, paired_clean_id=None)
            rows.append(pg)
            direct_clean = _row(task=task, seed=seed, phase="direct_exam", condition="clean",
                                source_playground_id=pg["run_id"], source_exam_id=None,
                                paired_clean_id=None)
            rows.append(direct_clean)
            for condition in normalized_conditions[1:]:
                rows.append(_row(task=task, seed=seed, phase="direct_exam", condition=condition,
                                 source_playground_id=pg["run_id"], source_exam_id=None,
                                 paired_clean_id=direct_clean["run_id"]))
            transfer_clean = _row(task=task, seed=seed, phase="transfer_exam", condition="clean",
                                  source_playground_id=pg["run_id"],
                                  source_exam_id=direct_clean["run_id"], paired_clean_id=None)
            rows.append(transfer_clean)
            for condition in normalized_conditions[1:]:
                rows.append(_row(task=task, seed=seed, phase="transfer_exam", condition=condition,
                                 source_playground_id=pg["run_id"],
                                 source_exam_id=direct_clean["run_id"],
                                 paired_clean_id=transfer_clean["run_id"]))
    body = {
        "schema": "vla-diag-rsi-firstwave-matrix-v1",
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "source_inventory_sha256": inventory["manifest_sha256"],
        "task_count": len(first_wave),
        "seed_count": len(normalized_seeds),
        "conditions": normalized_conditions,
        "include_ood": include_ood,
        "ood_exposure_contract": bool(ood_exposure_contract),
        "row_count": len(rows),
        "rows": rows,
        "score_boundary": dict(SCORE_BOUNDARY),
        "sealed_holdout_touched": False,
    }
    body["matrix_sha256"] = digest(body)
    validate_matrix(body, inventory=inventory)
    return body


def validate_matrix(matrix: Mapping[str, Any], *, inventory: Mapping[str, Any]) -> bool:
    _inventory.validate_inventory(inventory)
    _need(matrix.get("schema") == "vla-diag-rsi-firstwave-matrix-v1", "schema drift")
    _need(matrix.get("protocol") == PROTOCOL, "protocol drift")
    _need(matrix.get("experiment") == EXPERIMENT, "experiment drift")
    _need(matrix.get("source_inventory_sha256") == inventory["manifest_sha256"],
          "source inventory drift")
    _need(matrix.get("score_boundary") == SCORE_BOUNDARY, "score boundary drift")
    _need(matrix.get("sealed_holdout_touched") is False, "sealed holdout touched")
    _need(matrix.get("task_count") == 12, "first wave must contain 12 tasks")
    _need(matrix.get("conditions", [None])[0] == "clean", "clean must be first")
    _need(matrix.get("include_ood") is False or matrix.get("ood_exposure_contract") is True,
          "OOD rows lack exposure contract")
    rows = matrix.get("rows")
    _need(isinstance(rows, list) and len(rows) == matrix.get("row_count"),
          "row_count mismatch")
    allowed_tasks = set(inventory["first_wave"]["tasks"])
    allowed_conditions = set(matrix["conditions"])
    ids: set[str] = set()
    by_id: dict[str, Mapping[str, Any]] = {}
    for row in rows:
        _need(isinstance(row, Mapping), "row must be an object")
        rid = row.get("run_id")
        _need(isinstance(rid, str) and rid not in ids, "run IDs must be unique")
        ids.add(rid); by_id[rid] = row
        _need(row.get("task_id") in allowed_tasks, "row task is not first-wave")
        _need(row.get("condition") in allowed_conditions, "row condition is not declared")
        _need(row.get("status") == "planned", "matrix cannot claim executed rows")
        _need(row.get("score_eligible") is (row.get("phase") != "playground"),
              "score eligibility drift")
        _need(row.get("phase") in {"playground", "direct_exam", "transfer_exam"},
              "invalid phase")
        if row["phase"] == "playground":
            _need(row["condition"] == "clean", "Playground must be clean")
            _need(row["source_playground_id"] is None, "Playground has source dependency")
        else:
            _need(isinstance(row["source_playground_id"], str) and row["source_playground_id"],
                  "Exam lacks Playground dependency")
            _need(row["reset_allowed"] is False and row["skill_write_allowed"] is False,
                  "Exam lifecycle flags drift")
            if row["condition"] != "clean":
                _need(isinstance(row.get("paired_clean_id"), str),
                      "perturbed row lacks paired clean ID")
            if row["phase"] == "transfer_exam":
                _need(isinstance(row.get("source_exam_id"), str),
                      "Transfer row lacks source exam")
                source = by_id.get(row["source_exam_id"])
                if source is not None:
                    _need(source["phase"] == "direct_exam" and source["condition"] == "clean",
                          "Transfer source must be Direct clean")
    expected = matrix.get("matrix_sha256")
    _need(isinstance(expected, str) and expected == digest({k: v for k, v in matrix.items()
                                                            if k != "matrix_sha256"}),
          "matrix digest drift")
    return True


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, default=INVENTORY_DIR / "manifest_robodojo42_rsi_v1.json")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seeds", type=int, nargs="+", default=[0, 1])
    parser.add_argument("--conditions", nargs="+", default=list(DEFAULT_CONDITIONS))
    parser.add_argument("--include-ood", action="store_true")
    parser.add_argument("--ood-exposure-contract", action="store_true")
    args = parser.parse_args(argv)
    inventory = _load_inventory(args.inventory)
    matrix = compile_matrix(inventory=inventory, seeds=args.seeds,
                            conditions=args.conditions, include_ood=args.include_ood,
                            ood_exposure_contract=args.ood_exposure_contract)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(matrix, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8")
    print(json.dumps({"status": "planned", "row_count": matrix["row_count"],
                      "matrix_sha256": matrix["matrix_sha256"], "out": str(args.out)},
                     sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
