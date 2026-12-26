"""Build a fail-closed multi-suite task registry for VLA-Diag.

The registry joins the current four-suite LIBERO core, RoboDojo candidate
catalog, RoboTwin scene/observation admission, and RoboRSIBench/ASPIRE
tri-protocol smoke plan.  It is deliberately a scope/provenance artifact: it
does not convert a scene initialization, an official score, or a planned RUA
row into a benchmark result.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PROTOCOL = "vla-diag-multisuite-benchmark-registry-v1"
EXPERIMENT = "codex-076-multisuite-benchmark-registry"
SEALED_LIBERO_OBJECT_TASKS = frozenset({7, 8, 9})
ALLOWED_STATUS = {
    "frozen_core_manifest",
    "catalog_only",
    "partial_scene_observation_subset",
    "protocol_planned",
    "protocol_planned_bundle_blocked",
}
SCORE_BOUNDARY = {
    "physical_trials": 0,
    "model_scores": 0,
    "official_score_imported": False,
    "native_vla_leaderboard": False,
}

DEFAULT_INPUTS = {
    "libero_core": REPO / "experiments/shared/vla-diag-four-suite-core-probes/manifest_vla_diag_core_v1.json",
    "robodojo": REPO / "experiments/shared/codex-070-rua-rsi-transfer-admission/manifest_robodojo42_rsi_v1.json",
    "robotwin_audit": REPO / "artifacts/rua/codex-074/scene_smoke_audit.json",
    "robotwin_receipt": REPO / "experiments/shared/codex-074-robotwin-diverse-10-smoke/remote_smoke_receipt.json",
    "aspire_matrix": REPO / "artifacts/rua/codex-077/aspire_canonical_manifest.json",
}


class RegistryError(ValueError):
    """Raised for a registry inconsistency or score leakage."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise RegistryError(message)


def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def digest(value: Any) -> str:
    return sha256(_canonical(value)).hexdigest()


def file_digest(path: Path) -> str:
    h = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _read(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RegistryError(f"cannot read {path}: {exc}") from exc
    _need(isinstance(value, dict), f"{path} must contain a JSON object")
    return value


def _source(path: Path, *, role: str) -> dict[str, Any]:
    path = path.resolve()
    _need(path.is_file(), f"missing source artifact for {role}: {path}")
    return {"role": role, "path": str(path.relative_to(REPO)), "sha256": file_digest(path)}


def _core_suite(path: Path) -> dict[str, Any]:
    payload = _read(path)
    episodes = payload.get("episodes")
    _need(isinstance(episodes, list) and episodes, "LIBERO core manifest has no episodes")
    by_task: dict[str, dict[str, Any]] = {}
    for episode in episodes:
        _need(isinstance(episode, Mapping), "LIBERO episode row must be an object")
        task_uid = episode.get("task_uid")
        suite = episode.get("suite")
        _need(isinstance(task_uid, str) and task_uid, "LIBERO episode lacks task_uid")
        _need(isinstance(suite, str) and suite, f"LIBERO {task_uid} lacks suite")
        by_task.setdefault(task_uid, {
            "task_id": task_uid,
            "suite": suite,
            "task_name": episode.get("task_name"),
            "status": "frozen_core_manifest",
            "score_eligible": True,
            "held_out_ood": False,
        })
    seal = payload.get("seal_audit", {})
    _need(seal.get("sealed_holdout_touched") is False, "LIBERO core seal audit is not clean")
    _need(seal.get("num_tasks") == len(by_task) == 20, "LIBERO core task count drift")
    _need(set(seal.get("tasks_per_suite", {})) == {"libero_spatial", "libero_object", "libero_goal", "libero_10"},
          "LIBERO core suite coverage drift")
    return {
        "suite_id": "libero_core",
        "family": "LIBERO",
        "status": "frozen_core_manifest",
        "task_count": len(by_task),
        "score_eligible_task_count": len(by_task),
        "task_rows": sorted(by_task.values(), key=lambda row: row["task_id"]),
        "episode_count": len(episodes),
        "source_artifacts": [_source(path, role="frozen_core_manifest")],
        "evidence": {
            "sealed_holdout_touched": False,
            "independent_checker_required": True,
            "cpu_no_render_replay_required": True,
        },
    }


def _robodojo_suite(path: Path) -> dict[str, Any]:
    payload = _read(path)
    tasks = payload.get("tasks")
    _need(isinstance(tasks, list) and len(tasks) == 42, "RoboDojo catalog must contain 42 tasks")
    rows: list[dict[str, Any]] = []
    for task in tasks:
        _need(isinstance(task, Mapping), "RoboDojo task row must be an object")
        task_id = task.get("task_id")
        _need(isinstance(task_id, str) and task_id, "RoboDojo task lacks task_id")
        rows.append({
            "task_id": task_id,
            "suite": "robodojo",
            "task_name": task_id.split(":", 1)[-1],
            "status": "catalog_only",
            "score_eligible": False,
            "coverage_status": task.get("coverage_status"),
            "adapter_status": task.get("adapter_status"),
            "score_status": task.get("score_status"),
        })
    first_wave = payload.get("first_wave", {})
    return {
        "suite_id": "robodojo_catalog",
        "family": "RoboDojo",
        "status": "catalog_only",
        "task_count": len(rows),
        "score_eligible_task_count": 0,
        "task_rows": sorted(rows, key=lambda row: row["task_id"]),
        "first_wave_count": first_wave.get("task_count", 0),
        "source_artifacts": [_source(path, role="robodojo_candidate_catalog")],
        "evidence": {
            "physical_trials": 0,
            "official_score_imported": False,
            "next_required_gates": [
                "observation_action_contract", "independent_checker",
                "perturbation_replay", "cpu_no_render_replay",
            ],
        },
    }


def _robotwin_suite(audit_path: Path, receipt_path: Path) -> dict[str, Any]:
    audit = _read(audit_path)
    receipt = json.loads(receipt_path.read_text(encoding="utf-8-sig"))
    _need(isinstance(receipt, list) and len(receipt) == 10, "RoboTwin receipt must contain ten rows")
    _need(audit.get("status") == "partial_scene_observation_subset", "unexpected RoboTwin audit status")
    task_rows: list[dict[str, Any]] = []
    for row in receipt:
        _need(isinstance(row, Mapping), "RoboTwin receipt row must be an object")
        task_rows.append({
            "task_id": row.get("task"),
            "suite": "robotwin",
            "task_name": row.get("task"),
            "status": "scene_observation_admitted" if row.get("status") == "PASS" else "blocked",
            "score_eligible": False,
            "smoke_status": row.get("status"),
            "error": row.get("error"),
        })
    failures = [row for row in task_rows if row["status"] == "blocked"]
    return {
        "suite_id": "robotwin_diverse_10",
        "family": "RoboTwin",
        "status": "partial_scene_observation_subset",
        "task_count": len(task_rows),
        "initialized_task_count": sum(row["smoke_status"] == "PASS" for row in task_rows),
        "score_eligible_task_count": 0,
        "task_rows": sorted(task_rows, key=lambda row: row["task_id"]),
        "blocked_tasks": [row["task_id"] for row in failures],
        "source_artifacts": [
            _source(audit_path, role="robotwin_scene_observation_audit"),
            _source(receipt_path, role="robotwin_scene_observation_receipt"),
        ],
        "evidence": {
            "policy_trials": 0,
            "independent_checker_attached": False,
            "cpu_no_render_replay_attached": False,
            "official_score_imported": False,
        },
    }


def _aspire_suite(path: Path) -> dict[str, Any]:
    payload = _read(path)
    tasks = payload.get("tasks")
    _need(isinstance(tasks, list) and tasks, "ASPIRE plan has no candidate tasks")
    canonical = payload.get("schema_version") == "aspire-canonical-plan-v1"
    status = "protocol_planned_bundle_blocked" if canonical else "protocol_planned"
    rows: list[dict[str, Any]] = []
    for task in tasks:
        task_id = task.get("task_id")
        _need(isinstance(task_id, str) and task_id, "ASPIRE candidate lacks task_id")
        rows.append({
            "task_id": task_id,
            "suite": "roborsibench_aspire",
            "task_name": task.get("full_task_id", task_id),
            "status": status,
            "score_eligible": False,
            "scene": task.get("scene"),
            "target": task.get("target"),
            "depends_on": task.get("depends_on", []),
            "transfer_eligible": task.get("transfer_eligible"),
        })
    scope = payload.get("scope", {}) if canonical else {}
    protocols = scope.get("protocols", payload.get("protocols", []))
    planned_exam_count_total = scope.get("planned_exam_count_total", payload.get("row_count", 0))
    planned_exam_counts = scope.get("planned_exam_counts", {})
    return {
        "suite_id": "roborsibench_aspire",
        "family": "RoboRSIBench/ASPIRE",
        "status": status,
        "task_count": len(rows),
        "score_eligible_task_count": 0,
        "task_rows": rows,
        "protocols": protocols,
        "planned_row_count": planned_exam_count_total,
        "planned_exam_counts": planned_exam_counts,
        "pilot_conditions": payload.get("conditions", {}).get("pilot", []),
        "source_artifacts": [_source(
            path,
            role="aspire_canonical_task_manifest" if canonical else "aspire_tri_protocol_matrix",
        )],
        "evidence": {
            "physical_trials": 0,
            "official_score_imported": False,
            "real_policy_bundle_present": payload.get("real_policy_bundle_present", False),
            "independent_checker_required": True,
            "cpu_no_render_replay_required": True,
        },
    }


def build_registry(*, inputs: Mapping[str, Path] = DEFAULT_INPUTS) -> dict[str, Any]:
    suites = [
        _core_suite(inputs["libero_core"]),
        _robodojo_suite(inputs["robodojo"]),
        _robotwin_suite(inputs["robotwin_audit"], inputs["robotwin_receipt"]),
        _aspire_suite(inputs["aspire_matrix"]),
    ]
    body: dict[str, Any] = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "schema_version": "vla-diag-multisuite-registry-v1",
        "suites": suites,
        "summary": {
            "registered_suite_count": len(suites),
            "registered_task_count": sum(suite["task_count"] for suite in suites),
            "score_eligible_task_count": sum(suite["score_eligible_task_count"] for suite in suites),
            "candidate_or_planned_task_count": sum(
                suite["task_count"] - suite["score_eligible_task_count"] for suite in suites
            ),
        },
        "score_boundary": dict(SCORE_BOUNDARY),
        "sealed_holdout_touched": False,
    }
    validate_registry(body, check_digest=False)
    body["registry_sha256"] = digest(body)
    return body


def validate_registry(registry: Mapping[str, Any], *, check_digest: bool = True) -> bool:
    _need(registry.get("protocol") == PROTOCOL, "registry protocol drift")
    _need(registry.get("experiment") == EXPERIMENT, "registry experiment drift")
    _need(registry.get("score_boundary") == SCORE_BOUNDARY, "score boundary drift")
    _need(registry.get("sealed_holdout_touched") is False, "sealed holdout touched")
    suites = registry.get("suites")
    _need(isinstance(suites, list) and suites, "registry has no suites")
    suite_ids: set[str] = set()
    task_counts = 0
    eligible_counts = 0
    for suite in suites:
        _need(isinstance(suite, Mapping), "suite row must be an object")
        suite_id = suite.get("suite_id")
        _need(isinstance(suite_id, str) and suite_id not in suite_ids, "duplicate suite_id")
        suite_ids.add(suite_id)
        _need(suite.get("status") in ALLOWED_STATUS, f"invalid suite status: {suite.get('status')}")
        rows = suite.get("task_rows")
        _need(isinstance(rows, list), f"{suite_id} task_rows must be a list")
        _need(suite.get("task_count") == len(rows), f"{suite_id} task_count drift")
        ids: set[str] = set()
        for row in rows:
            _need(isinstance(row, Mapping), f"{suite_id} task row must be an object")
            task_id = row.get("task_id")
            _need(isinstance(task_id, str) and task_id and task_id not in ids, f"{suite_id} task IDs drift")
            ids.add(task_id)
            _need(row.get("score_eligible") is False or suite_id == "libero_core",
                  f"non-core suite {suite_id} cannot be score eligible")
            if row.get("suite") == "libero_object":
                _need(not any(str(task_id).endswith(f":{tid}") for tid in SEALED_LIBERO_OBJECT_TASKS),
                      "sealed LIBERO object task leaked into registry")
        source_artifacts = suite.get("source_artifacts")
        _need(isinstance(source_artifacts, list) and source_artifacts, f"{suite_id} lacks source artifacts")
        for source in source_artifacts:
            _need(isinstance(source, Mapping), f"{suite_id} source row must be an object")
            _need(isinstance(source.get("path"), str) and isinstance(source.get("sha256"), str)
                  and len(source["sha256"]) == 64, f"{suite_id} source hash missing")
        task_counts += len(rows)
        eligible_counts += sum(row.get("score_eligible") is True for row in rows)
    summary = registry.get("summary", {})
    _need(summary.get("registered_suite_count") == len(suites), "suite summary drift")
    _need(summary.get("registered_task_count") == task_counts, "task summary drift")
    _need(summary.get("score_eligible_task_count") == eligible_counts, "eligible summary drift")
    _need(summary.get("candidate_or_planned_task_count") == task_counts - eligible_counts,
          "candidate summary drift")
    if check_digest:
        observed = registry.get("registry_sha256")
        _need(isinstance(observed, str), "registry_sha256 missing")
        body = {key: value for key, value in registry.items() if key != "registry_sha256"}
        _need(observed == digest(body), "registry_sha256 drift")
    return True


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    registry = build_registry()
    validate_registry(registry)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(registry, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": "admission_registry_built",
        "suite_count": registry["summary"]["registered_suite_count"],
        "task_count": registry["summary"]["registered_task_count"],
        "score_eligible_task_count": registry["summary"]["score_eligible_task_count"],
        "registry_sha256": registry["registry_sha256"],
        "out": str(args.out),
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
