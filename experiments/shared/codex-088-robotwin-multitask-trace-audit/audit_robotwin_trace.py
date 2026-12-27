from __future__ import annotations

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
from typing import Any, Mapping

PROTOCOL = "vla-diag-robotwin-multitask-trace-audit-v1"
EXPERIMENT = "codex-088-robotwin-multitask-trace-audit"
TASKS = (
    "stack_blocks_two",
    "blocks_ranking_rgb",
    "stack_blocks_three",
    "blocks_ranking_size",
)
SEEDS = (51, 52, 53)
SCORE_BOUNDARY = {
    "physical_trials": 0,
    "model_scores": 0,
    "official_score_imported": False,
    "native_vla_leaderboard": False,
    "ood_claim_admitted": False,
}


class AuditError(ValueError):
    pass


def need(condition: bool, message: str) -> None:
    if not condition:
        raise AuditError(message)


def canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def digest(value: Any) -> str:
    return sha256(value if isinstance(value, bytes) else canonical(value)).hexdigest()


def file_sha256(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def finite(value: Any, name: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise AuditError(f"{name} is not numeric") from exc
    need(math.isfinite(number), f"{name} is not finite")
    return number


def _load(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise AuditError(f"cannot load {path}: {exc}") from exc


def _episode_summary(episode: Mapping[str, Any]) -> dict[str, Any]:
    task = episode.get("task")
    seed = episode.get("seed")
    need(task in TASKS, f"unexpected task: {task}")
    need(seed in SEEDS, f"unexpected seed for {task}: {seed}")
    need(isinstance(episode.get("success"), bool), f"success is not bool: {task}/{seed}")
    actions = episode.get("actions_executed")
    need(isinstance(actions, int) and actions > 0, f"invalid action count: {task}/{seed}")
    wall = finite(episode.get("episode_wall_s"), f"wall time {task}/{seed}")
    simulated = finite(episode.get("simulated_s"), f"sim time {task}/{seed}")
    need(simulated > 0.0, f"non-positive sim time: {task}/{seed}")
    physics_ticks = episode.get("physics_ticks")
    need(isinstance(physics_ticks, int) and physics_ticks > 0, f"invalid physics ticks: {task}/{seed}")
    need(episode.get("action_space") == "absolute_qpos", f"action contract drift: {task}/{seed}")
    ik_failures = episode.get("ik_unsolved_targets")
    need(isinstance(ik_failures, int) and ik_failures >= 0, f"invalid IK count: {task}/{seed}")
    predict = episode.get("predict_chunk")
    need(isinstance(predict, Mapping), f"predict_chunk missing: {task}/{seed}")
    samples = predict.get("samples")
    need(isinstance(samples, int) and samples > 0, f"invalid chunk samples: {task}/{seed}")
    p50 = finite(predict.get("p50_ms"), f"p50 inference {task}/{seed}")
    p95 = finite(predict.get("p95_ms"), f"p95 inference {task}/{seed}")
    mean = finite(predict.get("mean_ms"), f"mean inference {task}/{seed}")
    need(p50 >= 0.0 and p95 >= 0.0 and mean >= 0.0, f"negative inference time: {task}/{seed}")
    success = bool(episode["success"])
    failure_mode = episode.get("failure_mode")
    if success:
        failure_stage = "terminal_success_declared_by_official_runner"
    elif ik_failures:
        failure_stage = "ik_failure"
    elif failure_mode == "action limit reached":
        failure_stage = "budget_exhaustion"
    else:
        failure_stage = "unclassified_official_failure"
    return {
        "task": task,
        "seed": seed,
        "official_success": success,
        "actions_executed": actions,
        "failure_stage_evidence_only": failure_stage,
        "failure_mode_evidence_only": failure_mode,
        "episode_wall_s": wall,
        "simulated_s": simulated,
        "real_to_sim_ratio": wall / simulated,
        # This is only a non-negative wall-minus-simulation proxy; it is not a
        # decomposition of simulator, rendering and policy wait time.
        "wall_minus_sim_proxy_s": max(0.0, wall - simulated),
        "physics_ticks": physics_ticks,
        "effective_control_hz": finite(episode.get("effective_control_hz"), f"control hz {task}/{seed}"),
        "ik_unsolved_targets": ik_failures,
        "inference_mean_ms": mean,
        "inference_p50_ms": p50,
        "inference_p95_ms": p95,
        "chunk_samples": samples,
    }


def _validate_aux(aux: Mapping[str, Any], pairs: set[tuple[str, int]]) -> dict[str, Any]:
    need(aux.get("status") == "PASS", "auxiliary diagnostic report is not passed")
    records = aux.get("records")
    need(isinstance(records, list) and len(records) == len(pairs), "auxiliary record count drift")
    seen: set[tuple[str, int]] = set()
    fk_errors: list[float] = []
    for record in records:
        pair = (record.get("task"), record.get("seed"))
        need(pair in pairs, f"auxiliary pair missing from trace: {pair}")
        need(pair not in seen, f"duplicate auxiliary pair: {pair}")
        seen.add(pair)
        fk_errors.append(finite(record.get("fk_max_error_m"), f"FK error {pair}"))
        need(isinstance(record.get("initial_rgb"), str) and len(record["initial_rgb"]) == 64,
             f"initial RGB hash missing: {pair}")
    need(seen == pairs, "auxiliary pair coverage drift")
    return {
        "record_count": len(records),
        "max_fk_error_m": max(fk_errors),
        "diagnostic_first25_matches": aux.get("diagnostic_first25_matches"),
        "work_order": aux.get("work_order"),
    }


def _validate_intent(intent: Mapping[str, Any]) -> dict[str, Any]:
    # WO43-A is a separate diagnostic capture (seeds 48--50), not the same
    # held-out episodes as WO43-C (seeds 51--53).  We audit its own coverage
    # and keep the two evidence sets explicitly disjoint.
    need(intent.get("status") == "PASS", "object-intent report is not passed")
    records = intent.get("records")
    need(isinstance(records, list) and len(records) == 12, "object-intent record count drift")
    pairs: set[tuple[str, int]] = set()
    for record in records:
        pair = (record.get("task"), record.get("seed"))
        need(pair[0] in TASKS, f"unexpected object-intent task: {pair[0]}")
        need(isinstance(pair[1], int) and pair[1] in (48, 49, 50), f"unexpected object-intent seed: {pair[1]}")
        need(pair not in pairs, f"duplicate object-intent pair: {pair}")
        pairs.add(pair)
        need(isinstance(record.get("canonical_plan"), Mapping), f"canonical plan missing: {pair}")
        need(isinstance(record.get("labels"), list) and record["labels"], f"object labels missing: {pair}")
    need(pairs == {(task, seed) for task in TASKS for seed in (48, 49, 50)}, "object-intent pair coverage drift")
    return {
        "record_count": len(records),
        "work_order": intent.get("work_order"),
        "method": intent.get("method"),
        "seed_set": [48, 49, 50],
        "limitations": list(intent.get("limitations", [])),
    }


def audit(evidence_dir: Path) -> dict[str, Any]:
    evidence_dir = evidence_dir.expanduser().resolve()
    trace_path = evidence_dir / "heldout-vla-trace.json"
    aux_path = evidence_dir / "auxiliary_diagnostics.json"
    intent_path = evidence_dir / "object-intent-a.json"
    for path in (trace_path, aux_path, intent_path):
        need(path.is_file(), f"missing evidence file: {path}")
    trace = _load(trace_path)
    aux = _load(aux_path)
    intent = _load(intent_path)
    need(isinstance(trace, Mapping), "trace must be an object")
    need(trace.get("status") == "PASS", "official trace wrapper did not complete")
    need(trace.get("experiment") == "matrix-vla", "unexpected trace experiment")
    need(tuple(trace.get("requested_seeds", ())) == SEEDS, "requested seed coverage drift")
    instructions = trace.get("instruction_by_task")
    need(isinstance(instructions, Mapping) and set(instructions) == set(TASKS), "instruction coverage drift")
    episodes = trace.get("episodes")
    need(isinstance(episodes, list) and len(episodes) == len(TASKS) * len(SEEDS), "episode count drift")
    summaries = [_episode_summary(episode) for episode in episodes]
    pairs = {(row["task"], row["seed"]) for row in summaries}
    need(len(pairs) == len(summaries), "duplicate task/seed episode")
    need(pairs == {(task, seed) for task in TASKS for seed in SEEDS}, "task/seed coverage drift")
    aux_summary = _validate_aux(aux, pairs)
    intent_summary = _validate_intent(intent)
    official_success_count = sum(row["official_success"] for row in summaries)
    per_task: dict[str, Any] = {}
    for task in TASKS:
        rows = [row for row in summaries if row["task"] == task]
        per_task[task] = {
            "episode_count": len(rows),
            "official_success_evidence_count": sum(row["official_success"] for row in rows),
            "action_budget_exhaustion_count": sum(row["failure_stage_evidence_only"] == "budget_exhaustion" for row in rows),
            "mean_real_to_sim_ratio": sum(row["real_to_sim_ratio"] for row in rows) / len(rows),
            "p95_inference_ms_max": max(row["inference_p95_ms"] for row in rows),
        }
    all_ratios = [row["real_to_sim_ratio"] for row in summaries]
    all_p95 = [row["inference_p95_ms"] for row in summaries]
    body: dict[str, Any] = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "status": "trace_only_not_score_eligible",
        "source": {
            "host": "5090-15",
            "remote_root": "/data/chenqihang/vla-wam/reports/wo43",
            "work_order": aux_summary.get("work_order"),
            "model": "LingBot-VLA / matrix-vla",
            "mode_tag": trace.get("mode_tag"),
        },
        "coverage": {
            "suite": "RoboTwin 2.0",
            "tasks": list(TASKS),
            "task_count": len(TASKS),
            "seeds": list(SEEDS),
            "episode_count": len(summaries),
            "split": "heldout_seeds_51_53",
            "object_exposure_ledger_present": False,
            "ood_unseen_object_claim_admitted": False,
        },
        "episodes": summaries,
        "per_task": per_task,
        "official_evidence": {
            "wrapper_status": trace.get("status"),
            "official_success_evidence_count": official_success_count,
            "official_success_is_not_a_vla_diag_score": True,
        },
        "timing": {
            "mean_real_to_sim_ratio": sum(all_ratios) / len(all_ratios),
            "max_real_to_sim_ratio": max(all_ratios),
            "mean_wall_minus_sim_proxy_s": sum(row["wall_minus_sim_proxy_s"] for row in summaries) / len(summaries),
            "max_inference_p95_ms": max(all_p95),
            "interpretation": "wall_minus_sim is a non-negative proxy, not a causal decomposition of wait time",
        },
        "auxiliary_diagnostics": aux_summary,
        "object_intent_diagnostics": intent_summary,
        "gates": {
            "source_trace_verified": True,
            "independent_checker_verified": False,
            "strict_relaxed_weak_success_verified": False,
            "perturbation_replay_verified": False,
            "cpu_no_render_replay_verified": False,
            "score_eligible": False,
        },
        "score_boundary": dict(SCORE_BOUNDARY),
        "sealed_holdout_touched": False,
        "source_artifacts": [
            {"name": path.name, "path": str(path.relative_to(evidence_dir.parent.parent.parent)).replace("\\", "/"), "sha256": file_sha256(path)}
            for path in (trace_path, aux_path, intent_path)
        ],
        "notes": [
            "This is a copied trace audit from an existing remote run, not a new physical trial.",
            "The official success field is retained as evidence only and cannot populate model_scores.",
            "No independent checker, perturbation replay or CPU/no-render replay is present.",
            "Without an exposure ledger, held-out seeds do not establish unseen-object OOD or an architecture-level defect.",
        ],
    }
    body["audit_sha256"] = digest(body)
    return body


def validate_audit(audit_value: Mapping[str, Any]) -> bool:
    need(audit_value.get("protocol") == PROTOCOL, "protocol drift")
    need(audit_value.get("experiment") == EXPERIMENT, "experiment drift")
    need(audit_value.get("status") == "trace_only_not_score_eligible", "status drift")
    need(audit_value.get("coverage", {}).get("episode_count") == 12, "coverage drift")
    need(audit_value.get("gates", {}).get("score_eligible") is False, "score eligibility drift")
    need(audit_value.get("score_boundary") == SCORE_BOUNDARY, "score boundary drift")
    need(audit_value.get("sealed_holdout_touched") is False, "sealed holdout drift")
    observed = audit_value.get("audit_sha256")
    need(observed == digest({key: value for key, value in audit_value.items() if key != "audit_sha256"}), "audit digest drift")
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    result = audit(args.evidence_dir)
    validate_audit(result)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": result["status"], "episodes": result["coverage"]["episode_count"], "audit_sha256": result["audit_sha256"], "out": str(args.out)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

