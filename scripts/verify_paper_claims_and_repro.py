#!/usr/bin/env python3
"""Verify machine-backed claims used by the VLA-Diag paper."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
from paper_release import assemble, read
from paper_replay import digest


@dataclass
class Check:
    claim_id: str
    status: str
    observed: Any
    expected: Any
    artifacts: list[str]
    note: str = ""

def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))

def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_manifest_sha256(manifest: dict[str, Any]) -> str:
    """Match the core manifest generator's hash-before-self-field semantics."""
    payload = dict(manifest)
    payload.pop("manifest_sha256", None)
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()

def rel(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()

def make_check(root: Path, claim_id: str, observed: Any, expected: Any,
               artifacts: Iterable[Path], note: str = "") -> Check:
    return Check(claim_id, "PASS" if observed == expected else "FAIL", observed,
                 expected, [rel(root, path) for path in artifacts], note)

def report(checks: list[Check]) -> dict[str, Any]:
    failures = [item for item in checks if item.status == "FAIL"]
    return {"schema_version": "vla-diag-paper-claim-audit-v1",
            "status": "PASS" if not failures else "FAIL",
            "pass_count": len(checks) - len(failures),
            "fail_count": len(failures),
            "checks": [asdict(item) for item in checks]}

def verify_historical(root: Path = ROOT) -> dict[str, Any]:
    core = root / "experiments/shared/vla-diag-four-suite-core-probes"
    cal = root / "experiments/shared/vla-diag-known-fault-calibration"
    pace = root / "experiments/shared/vla-diag-multimodel-and-pace"
    stage8 = root / "experiments/shared/vla-diag-stage8-13arm-audit"
    manifest_path = core / "manifest_vla_diag_core_v1.json"
    feasibility_path = core / "feasibility_audit_summary.json"
    cal_path = cal / "calibration_summary.json"
    multimodel_path = pace / "multimodel_audit_manifest.json"
    table1_path = pace / "table1_multidim_capabilities.csv"
    table2_path = pace / "table2_stage7_pace_closed_loop.csv"
    rank_path = pace / "rank_stability_audit.json"
    stage8_path = stage8 / "stage8_13arm_unified_audit.json"
    required = [manifest_path, feasibility_path, cal_path, multimodel_path,
                table1_path, table2_path, rank_path, stage8_path,
                cal / "commitment.json", cal / "confusion_matrix_9x9.csv",
                pace / "figure5_stage7_pace_tradeoff.svg",
                pace / "figure4_cross_model_diagnostic_separation.svg",
                stage8 / "table3_stage8_13arm_full.csv"]
    checks: list[Check] = []
    for path in required:
        checks.append(make_check(root, f"artifact.exists.{rel(root, path)}",
                                 path.is_file(), True, [path]))
    if any(item.status == "FAIL" for item in checks):
        return report(checks)
    manifest = load_json(manifest_path)
    feasibility = load_json(feasibility_path)
    calibration = load_json(cal_path)
    multimodel = load_json(multimodel_path)
    rank = load_json(rank_path)
    stage8_summary = load_json(stage8_path)
    checks.append(make_check(root, "P0-1.manifest_sha256", canonical_manifest_sha256(manifest),
                             feasibility.get("manifest_sha256"),
                             [manifest_path, feasibility_path]))
    counts = feasibility.get("counts", {})
    checks.append(make_check(root, "P0-1.four_suites_twenty_tasks", {
        "suites": counts.get("suites_covered"),
        "source_tasks": counts.get("independent_source_tasks"),
        "episodes_per_model": counts.get("total_episodes_per_model")},
        {"suites": 4, "source_tasks": 20, "episodes_per_model": 560},
        [manifest_path, feasibility_path]))
    checks.append(make_check(root, "P0-3.holdout_sealed.core", {
        "manifest": manifest.get("seal_audit", {}).get("sealed_holdout_touched"),
        "audit": feasibility.get("seal_audit", {}).get("sealed_holdout_touched")},
        {"manifest": False, "audit": False}, [manifest_path, feasibility_path]))
    expected_probe_counts = {"C1_spatial": 11, "C2_rebind": 16,
        "C3a_displacement": 8, "C3b_grasp_slip": 8,
        "C4a_exo_target_occl": 8, "C4a_exo_bg_ctrl": 8,
        "C4b_wrist_blackout": 8, "C4c_proprio_offset": 8,
        "C5a_transient_occl": 7, "C5b_subgoal_interrupt": 5}
    probe_denoms = feasibility.get("per_probe_denominators", {})
    observed_probe_counts = {key: probe_denoms.get(key, {}).get("independent_source_tasks")
                             for key in expected_probe_counts}
    checks.append(make_check(root, "P0-2.C1_C5_probe_denominators",
        observed_probe_counts, expected_probe_counts, [feasibility_path]))
    single = calibration.get("single_fault_and_clean_benchmark", {})
    card_single = single.get("vla_diag_card", {})
    compound = calibration.get("multi_fault_compound_benchmark", {}).get("vla_diag_card", {})
    checks.append(make_check(root, "P0-5.known_fault_blind_calibration", {
        "exact_accuracy": card_single.get("exact_accuracy"),
        "macro_f1": card_single.get("macro_f1"),
        "normal_fpr": card_single.get("normal_negative_control_fpr"),
        "compound_jaccard": compound.get("mean_jaccard_similarity"),
        "commitment_verified": calibration.get("commitment_verified"),
        "sealed_holdout_touched": calibration.get("sealed_holdout_touched")},
        {"exact_accuracy": 1.0, "macro_f1": 1.0, "normal_fpr": 0.0,
         "compound_jaccard": 1.0, "commitment_verified": True,
         "sealed_holdout_touched": False}, [cal_path]))

    with table1_path.open(newline="", encoding="utf-8") as stream:
        table1 = list(csv.DictReader(stream))
    with table2_path.open(newline="", encoding="utf-8") as stream:
        table2 = list(csv.DictReader(stream))
    model_ids = [row["model_id"] for row in table1]
    provenance = multimodel.get("per_model_provenance", {})
    replay_total = sum(int(v.get("cpu_subprocess_replays_total", 0)) for v in provenance.values())
    replay_passed = sum(int(v.get("cpu_subprocess_replays_passed", 0)) for v in provenance.values())
    checks.append(make_check(root, "P0-6.eight_model_core_table", {
        "table_rows": len(table1),
        "manifest_models": multimodel.get("num_models_completed"),
        "unique_model_ids": len(set(model_ids)),
        "cpu_replays": [replay_passed, replay_total],
        "sealed_holdout_touched": multimodel.get("sealed_holdout_touched")},
        {"table_rows": 8, "manifest_models": 8, "unique_model_ids": 8,
         "cpu_replays": [4135, 4135], "sealed_holdout_touched": False},
        [table1_path, multimodel_path]))

    def pace_pair(model_id: str) -> dict[str, float]:
        row = next(row for row in table2 if row["model_id"] == model_id)
        return {"lockstep": float(row["lockstep_sr"]),
                "pace": float(row["pace_budgeted_sr"])}

    formula_ok = all(abs(float(row["pace_drop_pp"]) - 100.0 * (
        float(row["lockstep_sr"]) - float(row["pace_budgeted_sr"]))) < 0.02
        for row in table2)
    checks.append(make_check(root, "P0-7.pace_table_and_formula", {
        "table_rows": len(table2),
        "all_n": sorted({int(row["n_paired_episodes_per_track"]) for row in table2}),
        "sign_formula_ok": formula_ok,
        "pi05": pace_pair("pi05"),
        "pi0_fast": pace_pair("pi0_fast")},
        {"table_rows": 8, "all_n": [39], "sign_formula_ok": True,
         "pi05": {"lockstep": 0.74359, "pace": 0.717949},
         "pi0_fast": {"lockstep": 0.74359, "pace": 0.25641}},
        [table2_path],
        "pace_drop_pp is signed Lockstep minus Pace; Markdown displays its negation as Delta Pace."))

    sections = {key: value for key, value in rank.items() if isinstance(value, dict)}
    checks.append(make_check(root, "P0-9.rank_stability", {
        "ranked_sections": sorted(sections),
        "n_ranked_models": sorted({value.get("n_ranked_models") for value in sections.values()}),
        "has_leave_one_suite_out": all(
            "leave_one_suite_out_kendall_tau_b" in value for value in sections.values())},
        {"ranked_sections": ["C1_Spatial", "C2_Language", "C3_Recovery",
                              "C4_Sensor", "C5_Memory", "Clean"],
         "n_ranked_models": [7, 8], "has_leave_one_suite_out": True},
        [rank_path]))

    core48 = root / "experiments/shared/stage8-smolvla-onmanifold-bootstrap/onmanifold_core48.csv"
    clean = root / "experiments/shared/stage8-smolvla-onmanifold-bootstrap/onmanifold_clean_retention.csv"
    provenance8 = stage8_summary.get("input_provenance", {})
    checks.append(make_check(root, "P0-8.stage8_audit", {
        "arms": stage8_summary.get("total_arms_audited"),
        "dual_gate_passed": stage8_summary.get("dual_gate_passed_count"),
        "sealed_holdout_touched": stage8_summary.get("sealed_holdout_touched"),
        "core48_sha256_matches": sha256(core48) == provenance8.get("core48_sha256"),
        "clean_retention_sha256_matches": sha256(clean) == provenance8.get("clean_retention_sha256")},
        {"arms": 13, "dual_gate_passed": 0, "sealed_holdout_touched": False,
         "core48_sha256_matches": True, "clean_retention_sha256_matches": True},
        [stage8_path],
        "Negative dual-gate result; this does not certify Stage 8B or Stage 9 success."))
    return report(checks)


def verify(root: Path = ROOT, *, write_tex=False) -> dict[str, Any]:
    """Retain the archived eight-policy checks separately from the current manuscript."""
    old = verify_historical(root)
    if old['status'] != 'PASS':
        return old
    try:
        pins, files, result, tex, claims = assemble(root, write_tex=write_tex)
    except (ValueError, KeyError, OSError) as exc:
        return {'status': 'FAIL', 'pass_count': 0, 'fail_count': 1, 'error': str(exc), 'checks': []}
    artifacts = ['paper/main.tex', 'paper/references.bib', 'paper/build_paper.py', 'paper/REPRODUCE.md', 'paper/evidence/sources.json',
                 'scripts/paper_replay.py', 'scripts/paper_tables.py', 'scripts/paper_release.py',
                 'scripts/verify_paper_claims_and_repro.py', 'scripts/build_anonymous_repro_package.py', *tex]
    return dict(schema_version='vla-diag-paper-claim-audit-v2', status='PASS',
                pass_count=old['pass_count']+len(claims), fail_count=0,
                checks=old['checks'], checks_scope='Historical 8-policy regression checks, not the current main table',
                manuscript=dict(policies=list(result['models']), core=sum(x['n'] for x in result['models'].values()),
                                pace=sum(x['paired']['n']*4 for x in result['models'].values()),
                                paired_delta='100 * (Pace - Lockstep) in pp',
                                human_contact_review='pending', independent_author_review='pending',
                                heldout_prediction='not evaluated', submission_ready=False),
                sources=pins, paper_bindings=claims,
                artifacts_sha256_lf={path: digest(read(root, path)) for path in artifacts})


def check_release(root=ROOT):
    report = verify(root)
    if report['status'] != 'PASS' or report != load_json(root/'artifacts/paper_claim_audit.json'):
        raise ValueError('Audit or pinned manuscript changed. Review the diff before issuing a new release.')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, help='Emit a candidate release report for explicit diff review.')
    parser.add_argument('--write-tex', action='store_true', help='Regenerate derived fragments only, never input pins.')
    args = parser.parse_args()
    result = verify(write_tex=args.write_tex) if (args.output or args.write_tex) else check_release()
    if args.output and result['status'] == 'PASS':
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True)+'\n', encoding='utf-8', newline='\n')
    print(json.dumps({k: v for k, v in result.items() if k in ('status', 'pass_count', 'fail_count', 'error', 'manuscript')}, indent=2))
    return int(result['status'] != 'PASS')


if __name__ == '__main__':
    raise SystemExit(main())
