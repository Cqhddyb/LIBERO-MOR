"""Audit the score-free RoboTwin diverse-10 scene/observation smoke receipt.

This is an environment admission artifact, not a policy evaluation.  It proves
that the registered scene can initialize and expose the intended three RGB
views and 14-DoF state.  It deliberately does not turn the PASS/FAIL smoke
status into a model success rate.
"""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

PROTOCOL = "vla-diag-robotwin-scene-observation-smoke-v1"
EXPERIMENT = "codex-074-robotwin-diverse-10-smoke"
EXPECTED_TASKS = (
    "put_bottles_dustbin",
    "beat_block_hammer",
    "open_microwave",
    "open_laptop",
    "place_object_basket",
    "handover_mic",
    "place_dual_shoes",
    "click_bell",
    "lift_pot",
    "turn_switch",
)
CAMERAS = ("head_camera", "left_camera", "right_camera")
SCORE_BOUNDARY = {
    "policy_trials": 0,
    "model_scores": 0,
    "official_score_imported": False,
    "native_vla_leaderboard": False,
}


class AuditError(ValueError):
    pass


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise AuditError(message)


def digest(value: Any) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True,
                     separators=(",", ":"), allow_nan=False).encode("utf-8")
    return sha256(raw).hexdigest()


def _load(path: str | Path) -> Any:
    value = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    return value


def validate_rows(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    _need(isinstance(rows, list), "receipt must be a list")
    _need(len(rows) == len(EXPECTED_TASKS), "diverse-10 receipt must contain exactly ten rows")
    names = [row.get("task") for row in rows]
    _need(set(names) == set(EXPECTED_TASKS), "task set differs from the pinned diverse-10 registry")
    _need(len(names) == len(set(names)), "task names must be unique")
    out: list[dict[str, Any]] = []
    for row in rows:
        _need(isinstance(row, Mapping), "each smoke row must be an object")
        task = row.get("task")
        _need(isinstance(task, str) and task in EXPECTED_TASKS, f"unknown task: {task}")
        _need(row.get("mode_tag") == "[EXCLUSIVE]", f"{task} did not run in exclusive mode")
        status = row.get("status")
        _need(status in {"PASS", "FAIL"}, f"{task} has invalid smoke status")
        if status == "PASS":
            _need(isinstance(row.get("render_pci"), str) and row["render_pci"],
                  f"{task} is missing render PCI provenance")
            frames = row.get("frames")
            _need(isinstance(frames, Mapping) and set(frames) == set(CAMERAS),
                  f"{task} camera fields drift")
            for camera in CAMERAS:
                _need(frames[camera] == [240, 320, 3],
                      f"{task}/{camera} has unexpected RGB shape")
            _need(row.get("joint_shape") == [14], f"{task} joint state shape drift")
        else:
            _need(isinstance(row.get("error"), str) and row["error"],
                  f"{task} failure lacks an error")
            _need("score" not in row and "success" not in row,
                  f"{task} failure row must not carry a score")
        out.append(dict(row))
    return out


def build_audit(rows: Sequence[Mapping[str, Any]], *, source_log_sha256: str,
                source_manifest_sha256: str) -> dict[str, Any]:
    checked = validate_rows(rows)
    counts = {
        "PASS": sum(row["status"] == "PASS" for row in checked),
        "FAIL": sum(row["status"] == "FAIL" for row in checked),
    }
    failures = [
        {"task": row["task"], "error": row["error"]}
        for row in checked if row["status"] == "FAIL"
    ]
    body: dict[str, Any] = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "status": "admitted_scene_observation_subset" if counts["FAIL"] == 0
                  else "partial_scene_observation_subset",
        "coverage": {
            "registered_tasks": len(EXPECTED_TASKS),
            "initialized_tasks": counts["PASS"],
            "failed_tasks": counts["FAIL"],
            "initialization_rate": counts["PASS"] / len(EXPECTED_TASKS),
            "observation_contract": {
                "rgb_cameras": list(CAMERAS),
                "rgb_shape": [240, 320, 3],
                "joint_shape": [14],
            },
        },
        "failures": failures,
        "score_boundary": dict(SCORE_BOUNDARY),
        "sealed_holdout_touched": False,
        "evidence": {
            "source_log_sha256": source_log_sha256,
            "source_manifest_sha256": source_manifest_sha256,
            "official_policy_success_imported": False,
            "independent_checker_attached": False,
            "cpu_no_render_replay_attached": False,
        },
    }
    body["receipt_sha256"] = digest(body)
    return body


def validate_audit(receipt: Mapping[str, Any]) -> bool:
    _need(receipt.get("protocol") == PROTOCOL, "protocol drift")
    _need(receipt.get("experiment") == EXPERIMENT, "experiment drift")
    _need(receipt.get("score_boundary") == SCORE_BOUNDARY, "score boundary drift")
    _need(receipt.get("sealed_holdout_touched") is False, "sealed holdout touched")
    expected = digest({key: value for key, value in receipt.items()
                       if key != "receipt_sha256"})
    _need(receipt.get("receipt_sha256") == expected, "receipt digest drift")
    return True


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--log-sha256", required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    audit = build_audit(
        _load(args.receipt),
        source_log_sha256=args.log_sha256,
        source_manifest_sha256=args.manifest_sha256,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
    print(json.dumps({
        "status": audit["status"],
        "initialized_tasks": audit["coverage"]["initialized_tasks"],
        "failed_tasks": audit["coverage"]["failed_tasks"],
        "official_policy_success_imported": audit["evidence"]["official_policy_success_imported"],
        "receipt_sha256": audit["receipt_sha256"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
