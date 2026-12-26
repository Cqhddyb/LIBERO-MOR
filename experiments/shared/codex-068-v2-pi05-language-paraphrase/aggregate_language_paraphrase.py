"""Fail-closed aggregation for the Codex 068 Pi0.5 language extension.

The rollout uses the frozen v2 manifest plus a selector, so the aggregator
checks the paired 12-clean/12-paraphrase denominator against that selector and
requires an exact CPU/no-render replay before calling the extension admitted.
It never turns the observed ``env.check_success`` bit into a strict benchmark
score: strict/strict20/relaxed/weak remain explicit ``not_recorded`` fields
until an independent physical checker is attached.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Mapping

EXPECTED_SUITES = ("libero_spatial", "libero_object", "libero_goal", "libero_10")
EXPECTED_ROWS = 24
EXPECTED_PERTURBED = 12
EXPECTED_CLEAN = 12
SEALED = {7, 8, 9}
EXPERIMENT = "codex-068-v2-pi05-language-paraphrase"
PROTOCOL = "vla-diag-v2-pi05-language-paraphrase-admission-v1"


class AggregationError(ValueError):
    """Raised when a rollout or replay receipt violates the contract."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise AggregationError(message)


def _canonical(value: Any) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, allow_nan=False, sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _read_jsonl(path: Path) -> tuple[list[dict[str, Any]], str]:
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    _need(all(isinstance(row, dict) for row in rows), "all rollout rows must be objects")
    return rows, hashlib.sha256(raw).hexdigest()


def _kind(row: Mapping[str, Any]) -> str | None:
    value = row.get("kind", row.get("perturbation"))
    if value is None and isinstance(row.get("active_task_variant"), Mapping):
        value = row["active_task_variant"].get("kind")
    if isinstance(value, Mapping):
        for key in ("type", "kind", "name"):
            if value.get(key) is not None:
                return str(value[key])
        return None
    return None if value is None else str(value)


def _cell(row: Mapping[str, Any]) -> tuple[str, int, int, int]:
    key = row.get("pairing_key")
    if isinstance(key, Mapping):
        return (
            str(key["suite"]),
            int(key["task_id"]),
            int(key["seed_index"]),
            int(key["init_state_id"]),
        )
    return (
        str(row["suite"]),
        int(row["task_id"]),
        int(row["seed_index"]),
        int(row["init_state_id"]),
    )


def _variant_id(row: Mapping[str, Any]) -> str:
    return str(row.get("paired_variant_id", row.get("variant_id", "")))


def _validate_subset(subset: Mapping[str, Any]) -> set[str]:
    _need(
        subset.get("schema_version") == "vla-diag-v2-full-process-paired-subset-v1",
        "subset schema drift",
    )
    _need(subset.get("experiment") == EXPERIMENT, "subset experiment drift")
    selection = subset.get("selection", {})
    _need(selection.get("operator") == "paraphrase", "subset operator drift")
    _need(selection.get("family") == "language", "subset family drift")
    _need(selection.get("expected_perturbed_rows") == EXPECTED_PERTURBED, "perturbed denominator drift")
    _need(selection.get("expected_clean_rows") == EXPECTED_CLEAN, "clean denominator drift")
    _need(selection.get("expected_rollouts") == EXPECTED_ROWS, "rollout denominator drift")
    _need(selection.get("paired_clean") is True, "paired clean control is required")
    _need(selection.get("preserve_source_episode_ids") is True, "source episode IDs must be preserved")
    ids = subset.get("variant_ids")
    _need(isinstance(ids, list) and len(ids) == EXPECTED_PERTURBED, "variant ID denominator drift")
    _need(len(set(map(str, ids))) == EXPECTED_PERTURBED, "duplicate variant IDs")
    return {str(value) for value in ids}


def _validate_replay(replay: Mapping[str, Any]) -> None:
    _need(replay.get("mismatch_count") == 0, "CPU replay mismatch_count is nonzero")
    _need(replay.get("terminal_state_exact") is True, "CPU replay terminal state is not exact")
    _need(replay.get("success_exact") is True, "CPU replay success is not exact")


def aggregate(*, results: Path, subset: Path, replay: Path) -> dict[str, Any]:
    subset_obj = _read_json(subset)
    expected_ids = _validate_subset(subset_obj)
    rows, results_sha256 = _read_jsonl(results)
    _need(len(rows) == EXPECTED_ROWS, f"expected {EXPECTED_ROWS} rollout rows, got {len(rows)}")
    _need(all(bool(row.get("execution_valid")) for row in rows), "all rows must be execution_valid")
    _need(
        not any(
            str(row.get("suite")) == "libero_object"
            and int(row.get("task_id", -1)) in SEALED
            for row in rows
        ),
        "sealed libero_object task touched",
    )

    clean = [row for row in rows if row.get("condition") == "clean"]
    perturbed = [row for row in rows if row.get("condition") == "perturbed"]
    _need(len(clean) == EXPECTED_CLEAN, "expected 12 clean controls")
    _need(len(perturbed) == EXPECTED_PERTURBED, "expected 12 perturbed rows")
    _need(all(_kind(row) == "paraphrase" for row in perturbed), "perturbation kind drift")

    observed_ids = [_variant_id(row) for row in perturbed]
    _need(set(observed_ids) == expected_ids, "perturbed variant IDs drift")
    _need(len(observed_ids) == len(set(observed_ids)), "duplicate perturbed variant IDs")

    clean_by_pair = {_cell(row): row for row in clean}
    perturbed_by_pair = {_cell(row): row for row in perturbed}
    _need(len(clean_by_pair) == EXPECTED_CLEAN, "duplicate clean pairing cells")
    _need(len(perturbed_by_pair) == EXPECTED_PERTURBED, "duplicate perturbed pairing cells")
    _need(set(clean_by_pair) == set(perturbed_by_pair), "clean/perturbed pairing cells do not match")
    _need(
        {str(row.get("suite")) for row in rows} == set(EXPECTED_SUITES),
        "suite coverage drift",
    )

    replay_obj = _read_json(replay)
    _validate_replay(replay_obj)
    _need(replay_obj.get("physical_trials", 0) == 0, "replay receipt claims physical trials")
    _need(replay_obj.get("model_scores", 0) == 0, "replay receipt claims model scores")

    observed_success = {
        "clean": sum(bool(row.get("success")) for row in clean),
        "perturbed": sum(bool(row.get("success")) for row in perturbed),
    }
    return {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "status": "admitted_evidence_only",
        "denominator": {
            "total": EXPECTED_ROWS,
            "clean": EXPECTED_CLEAN,
            "perturbed": EXPECTED_PERTURBED,
            "suites": list(EXPECTED_SUITES),
            "operator": "paraphrase",
            "severity": "easy",
            "seed_index": 0,
        },
        "execution_valid": {"valid": EXPECTED_ROWS, "total": EXPECTED_ROWS},
        "observed_success": observed_success,
        "strict": "not_recorded",
        "strict20": "not_recorded",
        "relaxed": "not_recorded",
        "weak_success": "not_recorded",
        "replay": {
            "mismatch_count": replay_obj["mismatch_count"],
            "terminal_state_exact": replay_obj["terminal_state_exact"],
            "success_exact": replay_obj["success_exact"],
            "receipt_sha256": digest(replay_obj),
        },
        "source_subset_sha256": digest(subset_obj),
        "results_sha256": results_sha256,
        "score_boundary": {
            "physical_trials": 0,
            "model_scores": 0,
            "official_score_imported": False,
            "native_vla_leaderboard": False,
        },
        "sealed_holdout_touched": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--subset", type=Path, required=True)
    parser.add_argument("--replay", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    receipt = aggregate(results=args.results, subset=args.subset, replay=args.replay)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(receipt, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(receipt, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
