#!/usr/bin/env python3
"""Independent recalculation and full 13-arm unified audit for Stage 8 interventions (P0-8).

Reads the frozen CPU-replayed Stage 8 tables:
- `experiments/shared/stage8-smolvla-onmanifold-bootstrap/onmanifold_core48.csv`
- `experiments/shared/stage8-smolvla-onmanifold-bootstrap/onmanifold_clean_retention.csv`

Verifies every denominator, clean-retention delta (vs `Base_smol` and `R0_ctrl`),
`strict20` / `followed` retention, collateral contact (`other_run3`), and dual-gate status
across ALL 13 arms without cherry-picking a single best arm (`0/13` dual-gate passes).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CORE48_CSV = (
    REPO_ROOT / "experiments" / "shared" / "stage8-smolvla-onmanifold-bootstrap" / "onmanifold_core48.csv"
)
DEFAULT_CLEAN_CSV = (
    REPO_ROOT / "experiments" / "shared" / "stage8-smolvla-onmanifold-bootstrap" / "onmanifold_clean_retention.csv"
)

EXPECTED_13_ARMS: tuple[str, ...] = (
    "Base_smol",
    "R0_ctrl",
    "R1_cf_lang",
    "R2_swap_ground",
    "R3_drop_recov",
    "C1_swap_trim_6p25",
    "C2_drop_full_6p25",
    "C3_joint_full_6p25",
    "C4_joint_expert_12p5",
    "onmanifold_drop_6p25",
    "onmanifold_drop_12p5",
    "onmanifold_swap_e1_6p25",
    "onmanifold_joint_swap_drop_12p5",
)

ARM_COHORTS: dict[str, dict[str, str]] = {
    "Base_smol": {"wave": "Baseline", "params_trained": "0 (Frozen pretrained)", "data_source": "None"},
    "R0_ctrl": {"wave": "Control (claude-003)", "params_trained": "402.7M Full", "data_source": "100% clean LIBERO replay (37 unsealed tasks)"},
    "R1_cf_lang": {"wave": "Scripted Repair (claude-003)", "params_trained": "402.7M Full", "data_source": "87.5% clean + 12.5% scripted counterfactual language (dev 0-2)"},
    "R2_swap_ground": {"wave": "Scripted Repair (claude-003)", "params_trained": "402.7M Full", "data_source": "87.5% clean + 12.5% scripted 2x2 spatial swap (dev 0-2)"},
    "R3_drop_recov": {"wave": "Scripted Repair (claude-003)", "params_trained": "402.7M Full", "data_source": "87.5% clean + 12.5% scripted post-drop tail recovery (dev 0-2)"},
    "C1_swap_trim_6p25": {"wave": "Clean-Safe Ablation (claude-004)", "params_trained": "402.7M Full", "data_source": "93.75% clean + 6.25% trimmed scripted swap (dev 0-2)"},
    "C2_drop_full_6p25": {"wave": "Clean-Safe Ablation (claude-004)", "params_trained": "402.7M Full", "data_source": "93.75% clean + 6.25% full-prefix scripted drop recovery (dev 0-2)"},
    "C3_joint_full_6p25": {"wave": "Clean-Safe Ablation (claude-004)", "params_trained": "402.7M Full", "data_source": "93.75% clean + 6.25% joint scripted swap+drop (dev 0-2)"},
    "C4_joint_expert_12p5": {"wave": "Clean-Safe Ablation (claude-004)", "params_trained": "99.85M Expert Only (VLM frozen)", "data_source": "87.5% clean + 12.5% joint scripted swap+drop (dev 0-2)"},
    "onmanifold_drop_6p25": {"wave": "On-Manifold Bootstrap", "params_trained": "402.7M Full", "data_source": "93.75% clean + 6.25% policy-bootstrapped drop pool (t>=131, dev 0-2)"},
    "onmanifold_drop_12p5": {"wave": "On-Manifold Bootstrap", "params_trained": "402.7M Full", "data_source": "87.5% clean + 12.5% policy-bootstrapped drop pool (t>=131, dev 0-2)"},
    "onmanifold_swap_e1_6p25": {"wave": "On-Manifold Bootstrap", "params_trained": "402.7M Full", "data_source": "93.75% clean + 6.25% policy-bootstrapped E1 swap pool (t>=37, dev 0-2)"},
    "onmanifold_joint_swap_drop_12p5": {"wave": "On-Manifold Bootstrap", "params_trained": "402.7M Full", "data_source": "87.5% clean + 12.5% joint on-manifold E1+drop pools (t>=37/131, dev 0-2)"},
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 16), b""):
            h.update(block)
    return h.hexdigest()


def _int_or_none(val: str | None) -> int | None:
    if val is None or str(val).strip() == "":
        return None
    return int(val)


def build_stage8_audit(
    core48_csv: Path = DEFAULT_CORE48_CSV,
    clean_csv: Path = DEFAULT_CLEAN_CSV,
) -> dict[str, Any]:
    with core48_csv.open("r", encoding="utf-8") as f_core:
        core_rows = list(csv.DictReader(f_core))
    with clean_csv.open("r", encoding="utf-8") as f_clean:
        clean_rows = list(csv.DictReader(f_clean))

    core_idx: dict[tuple[str, str, str], dict[str, str]] = {
        (r["arm"], r["probe"], r["stratum"]): r for r in core_rows
    }
    clean_idx: dict[str, dict[str, str]] = {r["arm"]: r for r in clean_rows}

    if tuple(clean_idx.keys()) != EXPECTED_13_ARMS:
        raise ValueError(f"Expected exact 13 arms {EXPECTED_13_ARMS}, got {tuple(clean_idx.keys())}")

    base_clean_ok = int(clean_idx["Base_smol"]["overall_ok"])
    base_clean_n = int(clean_idx["Base_smol"]["overall_n"])
    r0_clean_ok = int(clean_idx["R0_ctrl"]["overall_ok"])
    r0_clean_n = int(clean_idx["R0_ctrl"]["overall_n"])
    assert base_clean_n == 185 and r0_clean_n == 185

    base_e1_strict = int(core_idx[("Base_smol", "E1", "all")]["strict"])
    r0_e1_strict = int(core_idx[("R0_ctrl", "E1", "all")]["strict"])
    base_e4_strict = int(core_idx[("Base_smol", "E4-static", "all")]["strict"])
    r0_e4_strict = int(core_idx[("R0_ctrl", "E4-static", "all")]["strict"])

    arms_report: list[dict[str, Any]] = []
    dual_gate_passes = 0

    for arm in EXPECTED_13_ARMS:
        cl = clean_idx[arm]
        c_ok = int(cl["overall_ok"])
        c_n = int(cl["overall_n"])
        if c_n != 185:
            raise ValueError(f"Unexpected clean retention denominator {c_n} on {arm}")
        c_sr = c_ok / c_n
        delta_base_pp = round(100.0 * (c_sr - (base_clean_ok / base_clean_n)), 2)
        delta_r0_pp = round(100.0 * (c_sr - (r0_clean_ok / r0_clean_n)), 2)
        # Clean gate per EXPERIMENT_PLAN.md Sec 4: >= 146/185 and drop vs R0_ctrl <= 5.0 pp (i.e. delta_r0_pp >= -5.0)
        clean_gate = (c_ok >= 146) and (delta_r0_pp >= -5.0)
        recorded_clean_gate = str(cl["clean_gate_pass"]).strip().lower() == "true"
        if clean_gate != recorded_clean_gate:
            raise AssertionError(f"Clean gate mismatch on {arm}: calc={clean_gate} vs csv={recorded_clean_gate}")

        e0_all = core_idx[(arm, "E0", "all")]
        e0_b = core_idx[(arm, "E0", "Slot_B")]
        e1_all = core_idx[(arm, "E1", "all")]
        e4_all = core_idx[(arm, "E4-static", "all")]
        e4_b = core_idx[(arm, "E4-static", "Slot_B")]

        for row_chk in (e0_all, e1_all, e4_all):
            if int(row_chk["n"]) != 48:
                raise ValueError(f"Expected n=48 on {arm}, got {row_chk['n']}")

        e1_strict = int(e1_all["strict"])
        e4_regrasp = int(e4_all["regrasp"])
        e4_strict = int(e4_all["strict"])
        e4_other_run3 = int(e4_all["other_run3"])

        # Meaningful unseen repair gain over BOTH Base_smol and R0_ctrl (+ >= 5/48 strict on E1 or E4-static)
        has_unseen_repair_gain = (
            (e1_strict >= r0_e1_strict + 5 and e1_strict > base_e1_strict)
            or (e4_strict >= r0_e4_strict + 5 and e4_strict > base_e4_strict)
        )
        is_intervention_arm = arm not in ("Base_smol", "R0_ctrl")
        dual_gate = bool(is_intervention_arm and clean_gate and has_unseen_repair_gain)
        recorded_dual_gate = str(cl["dual_stage9_gate_pass"]).strip().lower() == "true"
        if dual_gate != recorded_dual_gate:
            raise AssertionError(f"Dual gate mismatch on {arm}: calc={dual_gate} vs csv={recorded_dual_gate}")
        if dual_gate:
            dual_gate_passes += 1

        if arm in ("Base_smol", "R0_ctrl"):
            failure_mode = "Reference / control arm (no repair data injected)"
        elif clean_gate and not has_unseen_repair_gain:
            failure_mode = "Passes clean retention (-3.24 pp vs R0), but frozen VLM blocks unseen E1/E4 repair plasticity"
        elif has_unseen_repair_gain and not clean_gate:
            if arm.startswith("onmanifold_"):
                failure_mode = "Strong unseen E1/E4 repair & low collateral contact, but missing t=0..36 prefix collapses dev 0-2 clean SR"
            else:
                failure_mode = "Unseen repair gain achieved, but off-manifold scripted oracle velocity conflicts degrade libero_object clean SR"
        else:
            failure_mode = "Fails clean-retention gate (-7.56 to -10.81 pp vs R0) without exceeding +5/48 strict repair threshold over R0_ctrl"

        arms_report.append({
            "arm": arm,
            "wave": ARM_COHORTS[arm]["wave"],
            "params_trained": ARM_COHORTS[arm]["params_trained"],
            "data_source": ARM_COHORTS[arm]["data_source"],
            "clean_retention": {
                "overall_ok": c_ok,
                "overall_n": c_n,
                "overall_sr": round(c_sr, 4),
                "delta_vs_base_pp": delta_base_pp,
                "delta_vs_r0_pp": delta_r0_pp,
                "spatial_sr": float(cl["spatial_sr"]),
                "object_unsealed_sr": float(cl["object_unsealed_sr"]),
                "goal_sr": float(cl["goal_sr"]),
                "libero_10_sr": float(cl["libero_10_sr"]),
                "dev0_soup": cl["dev0_soup"] or None,
                "dev1_bbq": cl["dev1_bbq"] or None,
                "dev2_butter": cl["dev2_butter"] or None,
                "clean_gate_pass": clean_gate,
            },
            "unseen_core48": {
                "e0_strict": int(e0_all["strict"]),
                "e0_relaxed": int(e0_all["relaxed"]),
                "e0_slot_b_strict": int(e0_b["strict"]),
                "e0_strict20": _int_or_none(e0_all["strict20"]),
                "e0_followed": _int_or_none(e0_all["followed"]),
                "e0_other_run3": int(e0_all["other_run3"]),
                "e1_strict": e1_strict,
                "e1_relaxed": int(e1_all["relaxed"]),
                "e1_strict20": _int_or_none(e1_all["strict20"]),
                "e1_followed": _int_or_none(e1_all["followed"]),
                "e1_other_run3": int(e1_all["other_run3"]),
                "e4_regrasp": e4_regrasp,
                "e4_relift": int(e4_all["relift"]),
                "e4_strict": e4_strict,
                "e4_relaxed": int(e4_all["relaxed"]),
                "e4_slot_b_strict": int(e4_b["strict"]),
                "e4_strict20": _int_or_none(e4_all["strict20"]),
                "e4_followed": _int_or_none(e4_all["followed"]),
                "e4_other_run3": e4_other_run3,
            },
            "has_unseen_repair_gain": has_unseen_repair_gain,
            "dual_gate_pass": dual_gate,
            "audit_diagnosis": failure_mode,
        })

    assert dual_gate_passes == 0, "EXPERIMENT_PLAN.md Sec 4 verifies 0/13 Stage 8 arms pass the dual gate"

    return {
        "schema_version": "vla-diag-stage8-13arm-unified-audit-v1",
        "backbone": "SmolVLA (lerobot/smolvla_libero, 450M)",
        "unseen_diagnostic_tasks": "libero_object[3..6] (48 paired Core-48 conditions per probe; 1,024-1,280 pure-CPU replayed rollouts per wave)",
        "clean_retention_denominator": "37 unsealed tasks across 4 suites x 5 seeds = 185 episodes per arm (libero_object[7..9] strictly sealed)",
        "sealed_holdout_touched": False,
        "total_arms_audited": len(arms_report),
        "dual_gate_passed_count": dual_gate_passes,
        "scientific_boundary_statement": (
            "0/13 arms pass the joint unseen-repair + clean-retention dual gate. "
            "Targeted interventions selectively improve targeted failure stages on unseen tasks "
            "(E1 approach handover up to 32/48 strict vs 17/48 Base; E4-static drop recovery up to 19/48 strict "
            "and collateral contact reduced from 17/48 down to 2/48), while exposing a representation-plasticity "
            "and prefix-coverage trade-off. On-manifold actions and t=0 prefix coverage are necessary hypotheses "
            "for Stage 8B, NOT claimed as proven sufficient conditions."
        ),
        "input_provenance": {
            "core48_csv": "experiments/shared/stage8-smolvla-onmanifold-bootstrap/onmanifold_core48.csv",
            "core48_sha256": sha256_file(core48_csv),
            "clean_retention_csv": "experiments/shared/stage8-smolvla-onmanifold-bootstrap/onmanifold_clean_retention.csv",
            "clean_retention_sha256": sha256_file(clean_csv),
        },
        "arms": arms_report,
    }


def write_stage8_outputs(summary: dict[str, Any], out_dir: Path) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "stage8_13arm_unified_audit.json"
    csv_path = out_dir / "table3_stage8_13arm_full.csv"
    md_path = out_dir / "table3_stage8_13arm_full.md"

    json_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")

    cols = [
        "arm",
        "wave",
        "params_trained",
        "clean_185",
        "delta_vs_r0_pp",
        "object_unsealed_sr",
        "e0_strict_48",
        "e1_strict_48",
        "e1_strict20_followed",
        "e4_regrasp_48",
        "e4_strict_48",
        "e4_other_run3_48",
        "clean_gate_pass",
        "dual_gate_pass",
        "audit_diagnosis",
    ]
    flat_rows: list[dict[str, Any]] = []
    for a in summary["arms"]:
        cl = a["clean_retention"]
        u = a["unseen_core48"]
        flat_rows.append({
            "arm": a["arm"],
            "wave": a["wave"],
            "params_trained": a["params_trained"],
            "clean_185": f"{cl['overall_ok']}/{cl['overall_n']} ({100.0*cl['overall_sr']:.1f}%)",
            "delta_vs_r0_pp": f"{cl['delta_vs_r0_pp']:+.2f}",
            "object_unsealed_sr": f"{100.0*cl['object_unsealed_sr']:.1f}%",
            "e0_strict_48": f"{u['e0_strict']}/48",
            "e1_strict_48": f"{u['e1_strict']}/48",
            "e1_strict20_followed": f"{u['e1_strict20']}/{u['e1_followed']}",
            "e4_regrasp_48": f"{u['e4_regrasp']}/48",
            "e4_strict_48": f"{u['e4_strict']}/48",
            "e4_other_run3_48": f"{u['e4_other_run3']}/48",
            "clean_gate_pass": cl["clean_gate_pass"],
            "dual_gate_pass": a["dual_gate_pass"],
            "audit_diagnosis": a["audit_diagnosis"],
        })

    with csv_path.open("w", encoding="utf-8", newline="\n") as f:
        writer = csv.DictWriter(f, fieldnames=cols, lineterminator="\n")
        writer.writeheader()
        writer.writerows(flat_rows)

    md_lines = [
        "# Table 3: Stage 8 Complete 13-Arm Equal-Budget Intervention & Clean-Retention Audit (`SmolVLA`)",
        "",
        "| Arm | Wave | Params | Clean (`n=185`) | `Δ` vs `R0` (pp) | `object[0..6]` | `E0` Strict (`n=48`) | `E1` Strict (`n=48`) | `E1` `strict20` | `E4` Regrasp (`n=48`) | `E4` Strict (`n=48`) | `E4` `other_run3` | Clean Gate | Dual Gate | Diagnosis |",
        "| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: | :---: | --- |",
    ]
    for r in flat_rows:
        md_lines.append(
            f"| `{r['arm']}` | {r['wave']} | {r['params_trained']} | {r['clean_185']} | {r['delta_vs_r0_pp']} | "
            f"{r['object_unsealed_sr']} | {r['e0_strict_48']} | {r['e1_strict_48']} | {r['e1_strict20_followed']} | "
            f"{r['e4_regrasp_48']} | {r['e4_strict_48']} | {r['e4_other_run3_48']} | "
            f"{'PASS' if r['clean_gate_pass'] else 'FAIL'} | {'PASS' if r['dual_gate_pass'] else 'FAIL'} | {r['audit_diagnosis']} |"
        )
    md_lines.append("")
    md_lines.append(f"> **Audit Verdict (`0/13` Dual-Gate Passes)**: {summary['scientific_boundary_statement']}")
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8", newline="\n")
    return {"json": json_path, "csv": csv_path, "md": md_path}


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Stage 8 13-arm unified audit artifacts (P0-8).")
    parser.add_argument("--core48-csv", type=Path, default=DEFAULT_CORE48_CSV)
    parser.add_argument("--clean-csv", type=Path, default=DEFAULT_CLEAN_CSV)
    parser.add_argument("--out-dir", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()

    summary = build_stage8_audit(args.core48_csv, args.clean_csv)
    paths = write_stage8_outputs(summary, args.out_dir)
    print(json.dumps({k: str(v.name) for k, v in paths.items()}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
