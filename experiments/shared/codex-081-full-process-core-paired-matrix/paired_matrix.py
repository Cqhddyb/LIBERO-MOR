"""Compile a fail-closed paired matrix from the frozen VLA-Diag Core manifest.

The matrix is the concrete bridge from the generic full-process condition
registry to the existing 560-episode LIBERO core.  It contains no outcomes and
cannot enlarge the frozen denominator.  Every non-clean probe is paired with
the same task, init slot and seed's clean `s0` episode.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SOURCE = ROOT / "experiments/shared/vla-diag-four-suite-core-probes/manifest_vla_diag_core_v1.json"
PROTOCOL = "vla-diag-full-process-core-paired-matrix-v1"
EXPERIMENT = "codex-081-full-process-core-paired-matrix"
SEALED_TASKS = frozenset({"libero_object:7", "libero_object:8", "libero_object:9"})
EXPECTED_PROBES = (
    "s0", "C1_spatial", "C1C2_swapped_B", "C2_rebind", "C3a_displacement",
    "C3b_grasp_slip", "C4a_exo_bg_ctrl", "C4a_exo_target_occl", "C4b_wrist_blackout",
    "C4c_proprio_offset", "C5a_transient_occl", "C5b_subgoal_interrupt",
)
SCORE_BOUNDARY = {
    "physical_trials": 0,
    "model_scores": 0,
    "official_score_imported": False,
    "native_vla_leaderboard": False,
}


class MatrixError(ValueError):
    """Raised when the frozen core cannot produce a safe paired matrix."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise MatrixError(message)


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


def load_source(path: Path = SOURCE) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MatrixError(f"cannot read frozen core manifest: {path}") from exc
    _need(isinstance(value, dict), "core manifest must be an object")
    _need(value.get("seal_audit", {}).get("sealed_holdout_touched") is False,
          "frozen core seal audit is not clean")
    _need(value.get("seal_audit", {}).get("num_tasks") == 20, "core task count drift")
    return value


def _task_key(row: Mapping[str, Any]) -> tuple[str, int]:
    return str(row["pair_group_id"]), int(row["init_index"])


def build_matrix(source: Mapping[str, Any] | None = None) -> dict[str, Any]:
    source = source or load_source()
    episodes = source.get("episodes")
    _need(isinstance(episodes, list) and len(episodes) == 560, "core episode count drift")
    _need(set(source.get("per_probe", {})) == set(EXPECTED_PROBES), "probe inventory drift")
    by_key_probe: dict[tuple[tuple[str, int], str], dict[str, Any]] = {}
    by_episode: dict[str, dict[str, Any]] = {}
    for index, episode in enumerate(episodes):
        _need(isinstance(episode, Mapping), f"episodes[{index}] must be an object")
        episode = dict(episode)
        episode_id = episode.get("episode_id")
        _need(isinstance(episode_id, str) and episode_id and episode_id not in by_episode,
              f"duplicate episode_id: {episode_id}")
        suite = str(episode.get("suite"))
        task_uid = str(episode.get("task_uid"))
        _need(f"{suite}:{episode.get('suite_task_index')}" not in SEALED_TASKS,
              f"sealed task leaked: {suite}:{episode.get('suite_task_index')}")
        _need(episode.get("probe") in EXPECTED_PROBES, f"unknown probe: {episode.get('probe')}")
        key = (_task_key(episode), str(episode["probe"]))
        _need(key not in by_key_probe, f"duplicate task/init/probe key: {key}")
        by_key_probe[key] = episode
        by_episode[episode_id] = episode
    rows: list[dict[str, Any]] = []
    for episode in episodes:
        key = _task_key(episode)
        clean = by_key_probe.get((key, "s0"))
        _need(clean is not None, f"missing clean s0 pair for {episode['episode_id']}")
        _need(clean["suite"] == episode["suite"] and clean["task_uid"] == episode["task_uid"],
              f"clean pair task drift: {episode['episode_id']}")
        probe = str(episode["probe"])
        rows.append({
            "run_id": f"core-{episode['episode_id']}",
            "episode_id": episode["episode_id"],
            "suite": episode["suite"],
            "task_uid": episode["task_uid"],
            "task_name": episode["task_name"],
            "pair_group_id": episode["pair_group_id"],
            "init_index": episode["init_index"],
            "seed": episode["seed"],
            "probe": probe,
            "dimension": episode["dimension"],
            "condition_id": "clean" if probe == "s0" else f"core:{probe}",
            "paired_clean_id": clean["episode_id"],
            "condition_hidden_from_policy": probe != "s0",
            "score_eligible": False,
            "status": "planned",
            "required_artifacts": [
                "condition_receipt_sha256", "trajectory_sha256", "checker_sha256",
                "manifest_sha256", "replay_sha256",
            ],
        })
    body: dict[str, Any] = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "schema_version": "full-process-core-paired-matrix-v1",
        "source_manifest": {
            "path": str(SOURCE.relative_to(ROOT)).replace("\\", "/"),
            "sha256": file_digest(SOURCE),
            "episode_count": len(episodes),
            "task_count": 20,
        },
        "rows": rows,
        "row_count": len(rows),
        "clean_row_count": sum(row["probe"] == "s0" for row in rows),
        "perturbed_row_count": sum(row["probe"] != "s0" for row in rows),
        "pair_group_count": len({row["pair_group_id"] for row in rows}),
        "probe_counts": {probe: sum(row["probe"] == probe for row in rows) for probe in EXPECTED_PROBES},
        "dimension_counts": {dimension: sum(row["dimension"] == dimension for row in rows)
                             for dimension in sorted({row["dimension"] for row in rows})},
        "score_boundary": dict(SCORE_BOUNDARY),
        "sealed_holdout_touched": False,
    }
    validate_matrix(body, check_digest=False)
    body["matrix_sha256"] = digest(body)
    return body


def validate_matrix(matrix: Mapping[str, Any], *, check_digest: bool = True) -> bool:
    _need(matrix.get("protocol") == PROTOCOL, "protocol drift")
    _need(matrix.get("experiment") == EXPERIMENT, "experiment drift")
    rows = matrix.get("rows")
    _need(isinstance(rows, list) and len(rows) == 560, "row count drift")
    _need(matrix.get("clean_row_count") == 100, "clean row count drift")
    _need(matrix.get("perturbed_row_count") == 460, "perturbed row count drift")
    _need(matrix.get("pair_group_count") == 100, "pair group count drift")
    _need(matrix.get("score_boundary") == SCORE_BOUNDARY, "score boundary drift")
    _need(matrix.get("sealed_holdout_touched") is False, "sealed holdout touched")
    by_id = {row.get("episode_id"): row for row in rows}
    _need(len(by_id) == len(rows), "duplicate episode rows")
    for index, row in enumerate(rows):
        _need(row.get("probe") in EXPECTED_PROBES, f"rows[{index}] probe drift")
        _need(row.get("score_eligible") is False, f"rows[{index}] score leakage")
        _need(row.get("condition_hidden_from_policy") is (row.get("probe") != "s0"),
              f"rows[{index}] hidden-label drift")
        clean = by_id.get(row.get("paired_clean_id"))
        _need(clean is not None, f"rows[{index}] clean pair missing")
        _need(clean.get("probe") == "s0", f"rows[{index}] clean pair is not s0")
        _need(clean.get("suite") == row.get("suite") and clean.get("task_uid") == row.get("task_uid")
              and clean.get("pair_group_id") == row.get("pair_group_id")
              and clean.get("init_index") == row.get("init_index"),
              f"rows[{index}] clean pair identity drift")
    expected_counts = {probe: sum(row.get("probe") == probe for row in rows) for probe in EXPECTED_PROBES}
    _need(matrix.get("probe_counts") == expected_counts, "probe count summary drift")
    if check_digest:
        observed = matrix.get("matrix_sha256")
        _need(isinstance(observed, str), "matrix_sha256 missing")
        _need(observed == digest({key: val for key, val in matrix.items() if key != "matrix_sha256"}),
              "matrix digest drift")
    return True


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    matrix = build_matrix()
    validate_matrix(matrix)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(matrix, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": "paired_matrix_planned",
        "row_count": matrix["row_count"],
        "clean_row_count": matrix["clean_row_count"],
        "perturbed_row_count": matrix["perturbed_row_count"],
        "pair_group_count": matrix["pair_group_count"],
        "matrix_sha256": matrix["matrix_sha256"],
        "out": str(args.out),
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
