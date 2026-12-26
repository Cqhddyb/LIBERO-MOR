"""Compile an ASPIRE-backed RUA evaluation matrix without creating a trial.

The official RoboRSIBench ASPIRE interface is used as the policy ingress and
lifecycle.  VLA-Diag remains the owner of physical observations/actions,
independent scoring, timing, replay and the native leaderboard boundary.

This module is deliberately score-free.  It creates a deterministic run matrix
for a real runner once a trusted RoboRSIBench checkout and service assets are
available; it never imports the official ASPIRE success flag and never touches
LIBERO sealed tasks 7--9.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

PROTOCOL = "vla-diag-rua-roborsibench-aspire-lifecycle-matrix-v1"
EXPERIMENT = "codex-066-rua-aspire-lifecycle-matrix"
DOC_URL = "https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/policy-library/aspire/"
UPSTREAM_COMMIT = "fa00f0ef2bc1d91d594b9aa502c22133c9f538f7"
SEALED_TASKS = {"libero_object": {7, 8, 9}}
SCORE_BOUNDARY = {
    "physical_trials": 0,
    "model_scores": 0,
    "official_score_imported": False,
    "native_vla_leaderboard": False,
}


class MatrixError(ValueError):
    """Raised when a lifecycle matrix violates the admission contract."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise MatrixError(message)


def _canonical(value: Any) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, allow_nan=False, sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def digest(value: Any) -> str:
    return sha256(_canonical(value)).hexdigest()


def _token(value: Any, name: str) -> str:
    _need(isinstance(value, str) and value and value == value.strip(),
          f"{name} must be a non-empty token")
    _need(all(ch.isalnum() or ch in "-_" for ch in value),
          f"{name} contains an unsafe character")
    return value


def _seed(value: Any) -> int:
    _need(isinstance(value, int) and not isinstance(value, bool) and value >= 0,
          "seeds must be non-negative integers")
    return value


def _row(*, scene: str, target: str, seed: int, condition: str,
         phase: str, protocol: str) -> dict[str, Any]:
    if phase == "playground":
        return {
            "run_id": f"playground-{protocol}-{scene}-{target}-s{seed}-{condition}",
            "phase": phase,
            "protocol": protocol,
            "scene": scene,
            "target": target,
            "seed": seed,
            "condition": condition,
            "reset_allowed": True,
            "skill_write_allowed": True,
            "score_eligible": False,
            "required_artifacts": ["plan.json", "model-usage.json", "ports.json", "service-health.json", "run-receipt.json"],
            "requires": ["host_trace"],
        }
    row = {
        "run_id": f"exam-{protocol}-{scene}-{target}-s{seed}-{condition}",
        "phase": phase,
        "protocol": protocol,
        "scene": scene,
        "target": target,
        "seed": seed,
        "condition": condition,
        "reset_allowed": False,
        "skill_write_allowed": False,
        "score_eligible": True,
        "required_artifacts": [
            "plan.json", "model-usage.json", "ports.json", "service-health.json",
            "run-receipt.json", "checker-receipt.json", "cpu-replay-receipt.json",
            "behavior/frozen-manifest.sha256",
        ],
        "requires": [
            "host_trace", "independent_vla_diag_checker", "strict", "strict20",
            "relaxed", "weak_success", "cpu_no_render_replay", "timing",
        ],
    }
    if protocol == "transfer":
        row["requires"].append("source_exam_dependency")
    return row


def compile_matrix(*, scene: str, target: str, seeds: Sequence[int],
                    conditions: Sequence[str], include_playground: bool = True,
                    include_direct_exam: bool = True,
                    include_transfer_exam: bool = True) -> dict[str, Any]:
    scene = _token(scene, "scene")
    target = _token(target, "target")
    _need(seeds, "at least one seed is required")
    _need(conditions, "at least one condition is required")
    normalized_seeds = [_seed(item) for item in seeds]
    normalized_conditions = [_token(item, "condition") for item in conditions]
    _need(len(set(normalized_seeds)) == len(normalized_seeds), "duplicate seeds")
    _need(len(set(normalized_conditions)) == len(normalized_conditions), "duplicate conditions")
    rows: list[dict[str, Any]] = []
    if include_playground:
        rows.extend(
            _row(scene=scene, target=target, seed=seed, condition=condition,
                 phase="playground", protocol="direct")
            for seed in normalized_seeds for condition in normalized_conditions
        )
    if include_direct_exam:
        rows.extend(
            _row(scene=scene, target=target, seed=seed, condition=condition,
                 phase="exam", protocol="direct")
            for seed in normalized_seeds for condition in normalized_conditions
        )
    if include_transfer_exam:
        rows.extend(
            _row(scene=scene, target=target, seed=seed, condition=condition,
                 phase="exam", protocol="transfer")
            for seed in normalized_seeds for condition in normalized_conditions
        )
    matrix = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "source_document": DOC_URL,
        "official_upstream_commit": UPSTREAM_COMMIT,
        "scene": scene,
        "target": target,
        "seeds": normalized_seeds,
        "conditions": normalized_conditions,
        "rows": rows,
        "row_count": len(rows),
        "score_boundary": dict(SCORE_BOUNDARY),
        "sealed_holdout_touched": False,
        "admission": {
            "playground_rows_score_eligible": False,
            "exam_rows_require_independent_checker": True,
            "exam_rows_require_cpu_replay": True,
            "official_done_is_not_score": True,
        },
    }
    return validate_matrix(matrix)


def validate_matrix(matrix: Mapping[str, Any]) -> dict[str, Any]:
    _need(matrix.get("protocol") == PROTOCOL, "protocol drift")
    _need(matrix.get("experiment") == EXPERIMENT, "experiment drift")
    _need(matrix.get("official_upstream_commit") == UPSTREAM_COMMIT,
          "upstream commit drift")
    _need(matrix.get("score_boundary") == SCORE_BOUNDARY, "score boundary drift")
    _need(matrix.get("sealed_holdout_touched") is False, "sealed holdout touched")
    rows = matrix.get("rows")
    _need(isinstance(rows, list) and rows, "rows must be a non-empty list")
    ids: set[str] = set()
    for row in rows:
        _need(isinstance(row, Mapping), "row must be an object")
        run_id = row.get("run_id")
        _need(isinstance(run_id, str) and run_id not in ids, "duplicate run_id")
        ids.add(run_id)
        phase = row.get("phase")
        _need(phase in {"playground", "exam"}, "invalid phase")
        _need(row.get("protocol") in {"direct", "transfer"}, "invalid protocol")
        if phase == "playground":
            _need(row.get("score_eligible") is False, "playground cannot be score eligible")
            _need(row.get("reset_allowed") is True, "playground must allow reset")
            _need(row.get("skill_write_allowed") is True, "playground must allow skill writes")
            _need("independent_vla_diag_checker" not in row.get("requires", []),
                  "playground cannot require score admission")
        else:
            _need(row.get("score_eligible") is True, "exam must be score eligible candidate")
            _need(row.get("reset_allowed") is False, "exam cannot reset")
            _need(row.get("skill_write_allowed") is False, "exam cannot write skills")
            required = set(row.get("requires", []))
            _need({"independent_vla_diag_checker", "cpu_no_render_replay", "strict", "strict20", "relaxed", "weak_success"} <= required,
                  "exam row is missing independent admission requirements")
            if row.get("protocol") == "transfer":
                _need("source_exam_dependency" in required, "transfer row lacks source dependency")
    return dict(matrix)


def build_receipt(matrix: Mapping[str, Any]) -> dict[str, Any]:
    checked = validate_matrix(matrix)
    receipt = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "status": "compiled",
        "matrix_sha256": digest(checked),
        "row_count": len(checked["rows"]),
        "score_boundary": dict(SCORE_BOUNDARY),
        "sealed_holdout_touched": False,
        "physical_trials": 0,
        "model_scores": 0,
    }
    return receipt


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--seeds", nargs="+", type=int, required=True)
    parser.add_argument("--conditions", nargs="+", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--no-playground", action="store_true")
    parser.add_argument("--no-direct-exam", action="store_true")
    parser.add_argument("--no-transfer-exam", action="store_true")
    args = parser.parse_args(argv)
    matrix = compile_matrix(
        scene=args.scene,
        target=args.target,
        seeds=args.seeds,
        conditions=args.conditions,
        include_playground=not args.no_playground,
        include_direct_exam=not args.no_direct_exam,
        include_transfer_exam=not args.no_transfer_exam,
    )
    receipt = build_receipt(matrix)
    payload = {"matrix": matrix, "receipt": receipt}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(receipt, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
