"""Audit existing FastWAM evidence and emit a candidate full-process card.

This is a provenance integration, not a new policy trial.  It links Codex 052's
independent physical checker to Codex 106's fresh CPU/no-render replay using
file hashes, then emits one backend-neutral Codex 041 episode/card.  The
release wrapper remains outside the native leaderboard and keeps the main
benchmark score boundary at zero because this is one clean extension episode,
not the pre-registered perturbation battery.
"""
from __future__ import annotations

from hashlib import sha256
import importlib.util
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
SHARED = ROOT / "experiments" / "shared"
OUT = ROOT / "artifacts" / "benchmark" / "codex-357" / "robotwin_fastwam_candidate_card.json"
PROTOCOL = "vla-diag-robotwin-candidate-card-v1"


class AdmissionError(ValueError):
    pass


def need(condition: bool, message: str) -> None:
    if not condition:
        raise AdmissionError(message)


def file_sha(path: Path) -> str:
    need(path.is_file(), f"missing artifact: {path}")
    # Historical RoboTwin receipts were produced on Linux (LF). Windows
    # worktrees may check the same tracked JSON out as CRLF, so provenance
    # hashes are computed over the canonical LF byte stream.
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return sha256(data).hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    need(path.is_file(), f"missing JSON: {path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    need(isinstance(value, dict), f"JSON object required: {path}")
    return value


def load_card_module():
    path = SHARED / "codex-041-full-process-diagnostic-card" / "full_process_card.py"
    spec = importlib.util.spec_from_file_location("card041_for_357", path)
    need(spec is not None and spec.loader is not None, "cannot load Codex 041 card")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_archive_module():
    path = SHARED / "codex-106-robotwin-fastwam-replay" / "archive106.py"
    spec = importlib.util.spec_from_file_location("archive106_for_357", path)
    need(spec is not None and spec.loader is not None, "cannot load Codex 106 archive checker")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def derive_event_evidence(trace: dict[str, Any]) -> dict[str, int | None]:
    """Extract only process events explicitly instrumented by the source trace.

    Codex 052 records physical phase and terminal-hold frames, but it does not
    expose route, grasp, transport, release, drop, regrasp, or recovery event
    boundaries.  Those remain unobserved rather than being converted to zero.
    """
    physical = [event for event in trace.get("events", [])
                if event.get("kind") == "physical_state"]
    terminal = [event for event in physical
                if event.get("phase") == "terminal_hold"]
    if not terminal:
        return {name: None for name in (
            "route", "first_grasp", "transport", "release", "drop",
            "regrasp", "recovery", "terminal_hold",
        )}
    first = terminal[0]
    frame = first.get("physical_frame")
    need(isinstance(frame, int) and frame >= 0,
         "terminal_hold physical frame is not a valid tick")
    return {
        "route": None,
        "first_grasp": None,
        "transport": None,
        "release": None,
        "drop": None,
        "regrasp": None,
        "recovery": None,
        "terminal_hold": frame,
    }


def audit_sources() -> dict[str, Any]:
    c052 = SHARED / "codex-052-robotwin-fastwam-independent-check"
    c106 = SHARED / "codex-106-robotwin-fastwam-replay"
    provenance_path = c052 / "provenance_receipt.json"
    contract_path = c052 / "contract.json"
    trace_path = c052 / "trace_lift_pot_seed0_expertcheck_20261226.json"
    replay_path = c106 / "receipt.json"
    archive_path = c106 / "archive.json"
    provenance = load_json(provenance_path)
    contract = load_json(contract_path)
    trace = load_json(trace_path)
    replay = load_json(replay_path)
    archive = load_json(archive_path)

    archive_module = load_archive_module()
    recomputed_archive = archive_module.audit()
    need(recomputed_archive == archive,
         "Codex 106 archive does not reproduce from the pinned trace")

    canonical_run = provenance["canonical_run"]
    checker = canonical_run["independent_check"]
    need(canonical_run["canonical"] is True and canonical_run["expert_check"] is True,
         "Codex 052 canonical expert-check run is not selected")
    need(canonical_run["task_name"] == "lift_pot" and canonical_run["seed"] == 0,
         "Codex 052 task/seed drift")
    need(canonical_run["trace_file_sha256"] == file_sha(trace_path),
         "Codex 052 trace file digest drift")
    need(trace["trace_sha256"] == canonical_run["canonical_trace_sha256"],
         "Codex 052 canonical trace digest drift")
    need(archive["input_lf"] == file_sha(trace_path) and
         archive["canonical"] == trace["trace_sha256"],
         "Codex 106 archive is not bound to Codex 052 trace")
    need(archive["physical_checks"] == replay["matched_checks"] == 8058,
         "CPU replay physical-check count drift")
    need(replay["projection_match"] is True and replay["mismatch"] is None and
         replay["cuda"] is False and replay["renderer"] is False and
         replay["new_policy_calls"] == 0 and replay["admitted_trials"] == 0,
         "CPU/no-render replay gate failed")
    need(replay["actions_sha256"] == archive["actions_sha256"] and
         replay["matched_prefix_sha256"] == archive["geometry_sha256"],
         "CPU replay hashes are not bound to the recomputed archive")
    need(replay["completed_calls"] == 131 and
         replay["hold_counts"] == {"relaxed": 20, "strict": 20, "weak": 20},
         "CPU replay command/hold count drift")
    need(checker["strict"] is True and checker["strict20"] is True and
         checker["relaxed"] is True and checker["weak"] is True and
         checker["observed_hold_frames"] == 20,
         "independent checker gate failed")
    need(provenance["score_boundary"]["admitted_physical_trials"] == 0 and
         provenance["score_boundary"]["model_scores"] == 0 and
         provenance["score_boundary"]["official_score_imported"] is False,
         "source evidence crossed score boundary")
    need(contract["score_boundary"]["cpu_no_render_replay_required"] is True,
         "Codex 052 contract drift")

    return {
        "provenance_path": provenance_path,
        "contract_path": contract_path,
        "trace_path": trace_path,
        "replay_path": replay_path,
        "archive_path": archive_path,
        "provenance": provenance,
        "contract": contract,
        "trace": trace,
        "replay": replay,
        "archive": archive,
        "event_evidence": derive_event_evidence(trace),
    }


def build_candidate() -> dict[str, Any]:
    src = audit_sources()
    card = load_card_module()
    trajectory_sha = file_sha(src["trace_path"])
    checker_sha = file_sha(src["provenance_path"])
    manifest_sha = file_sha(src["contract_path"])
    replay_sha = file_sha(src["replay_path"])
    checker = src["provenance"]["canonical_run"]["independent_check"]
    event_evidence = src["event_evidence"]
    row = {
        "episode_id": "robotwin2::fastwam::lift_pot::demo_clean::seed0",
        "suite": "robotwin2",
        "task_id": "lift_pot",
        "split": "clean",
        "condition": "demo_clean",
        "status": "scored",
        "strict": checker["strict"],
        "strict20": checker["strict20"],
        "relaxed": checker["relaxed"],
        "weak_success": checker["weak"],
        "weak_success_reasons": [],
        # Only terminal_hold is explicitly instrumented by the source trace.
        # Route/grasp/transport/release/recovery remain unobserved, not zero.
        "events": event_evidence,
        "timing": {
            "available": False,
            "wall_s": None,
            "sim_s": None,
            "policy_wait_s": None,
            "p50_latency_ms": None,
            "p95_latency_ms": None,
            "rtf": None,
        },
        "ood": {"is_ood": False, "axes": [], "seen_status": "unknown"},
        "provenance": {
            "trajectory_sha256": trajectory_sha,
            "checker_sha256": checker_sha,
            "manifest_sha256": manifest_sha,
            "replay_sha256": replay_sha,
        },
    }
    card.validate_episode(row)
    identity = {
        "model": "FastWAM",
        "backend": "robotwin-wam",
        "run_id": "codex-052-canonical-expert-check-plus-codex-106-replay",
        "native_vla_leaderboard": False,
        "official_aspire_score_claimed": False,
        "sealed_holdout_touched": False,
        "candidate_extension_only": True,
        "main_denominator_included": False,
    }
    result_card = card.build_card(
        [row], identity=identity,
        manifest_task_keys=["robotwin2::lift_pot"],
        source_artifacts=[
            {"path": str(src["provenance_path"].relative_to(ROOT)), "sha256": checker_sha},
            {"path": str(src["trace_path"].relative_to(ROOT)), "sha256": trajectory_sha},
            {"path": str(src["replay_path"].relative_to(ROOT)), "sha256": replay_sha},
        ],
        evidence={
            "independent_checker": "codex-052",
            "cpu_no_render_replay": "codex-106",
            "replay_projection_match": True,
            "main_benchmark_admission": False,
            "not_a_new_trial": True,
            "training_exposure_ledger": "absent; seen_status remains unknown",
        },
        event_eligibility={
            name: ([row["episode_id"]] if row["events"][name] is not None else [])
            for name in card.EVENTS
        },
    )
    return {
        "protocol": PROTOCOL,
        "status": "candidate_extension_card",
        "admission": {
            "candidate_score_eligible": False,
            "main_denominator_included": False,
            "physical_trials": 0,
            "model_scores": 0,
            "official_score_imported": False,
            "native_vla_leaderboard": False,
            "sealed_holdout_touched": False,
            "reason": "one clean RoboTwin extension episode; no perturbation battery or multi-task WAM release",
        },
        "source_audit": {
            "codex052_provenance_sha256": checker_sha,
            "codex052_trace_sha256": trajectory_sha,
            "codex106_replay_receipt_sha256": replay_sha,
            "codex106_archive_sha256": file_sha(src["archive_path"]),
            "matched_physical_checks": src["replay"]["matched_checks"],
            "strict20_hold_frames": src["replay"]["hold_counts"]["strict"],
            "terminal_hold_first_physical_frame": src["event_evidence"]["terminal_hold"],
            "replay_actions_sha256": src["replay"]["actions_sha256"],
            "replay_geometry_sha256": src["replay"]["matched_prefix_sha256"],
        },
        "card": result_card,
    }


def write_candidate(path: Path = OUT) -> dict[str, Any]:
    result = build_candidate()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")
    return result


if __name__ == "__main__":
    result = write_candidate()
    print(json.dumps({
        "status": result["status"],
        "candidate_score_eligible": result["admission"]["candidate_score_eligible"],
        "main_denominator_included": result["admission"]["main_denominator_included"],
        "matched_physical_checks": result["source_audit"]["matched_physical_checks"],
        "out": str(OUT),
    }, ensure_ascii=False, sort_keys=True))
