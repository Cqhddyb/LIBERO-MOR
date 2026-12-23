#!/usr/bin/env python3
"""Blind Diagnostic Card fault classifier and Endpoint-SR-Only baseline (P0-5).

Reads ONLY anonymized `blind_evidence.json` (zero imports from the injector, zero access
to `ground_truth_key.json`). Emits locked `blind_predictions.json` containing:
1. `vla_diag_card`: Multi-label rule-based Diagnostic Card classifier with explicit
   `insufficient_evidence` abstention when active probes are missing/untested.
2. `endpoint_sr_baseline`: Nearest-centroid classifier fitted on the dev split using ONLY
   Clean (`s=0`) endpoint success rates (overall + 4 suites).
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Mapping, Sequence


REQUIRED_ACTIVE_PROBES: tuple[str, ...] = (
    "s0",
    "C1_spatial",
    "C2_rebind",
    "C3a_displacement",
    "C3b_grasp_slip",
    "C4a_exo_target_occl",
    "C4a_exo_bg_ctrl",
    "C4b_wrist_blackout",
    "C4c_proprio_offset",
)


def extract_clean_endpoint_sr_vector(evidence: Mapping[str, Any]) -> list[float]:
    """5-D Clean (`s=0`) endpoint strict SR vector: [overall, spatial, object, goal, libero_10]."""
    s0_sr = float(evidence.get("probes", {}).get("s0", {}).get("strict_sr") or 0.0)
    ps = evidence.get("per_suite", {})
    vec = [s0_sr]
    for sname in ("libero_spatial", "libero_object", "libero_goal", "libero_10"):
        val = ps.get(sname, {}).get("s0_clean", {}).get("strict_sr")
        vec.append(float(val if val is not None else s0_sr))
    return vec


def fit_endpoint_sr_centroids(
    dev_subjects: Sequence[Mapping[str, Any]],
    single_classes: Sequence[str],
) -> dict[str, list[float]]:
    centroids: dict[str, list[float]] = {}
    for cls in single_classes:
        vecs = [
            extract_clean_endpoint_sr_vector(d["evidence"])
            for d in dev_subjects
            if d.get("fault_key") == cls
        ]
        if vecs:
            dim = len(vecs[0])
            centroids[cls] = [sum(v[i] for v in vecs) / len(vecs) for i in range(dim)]
    return centroids


def predict_endpoint_sr_baseline(
    evidence: Mapping[str, Any],
    centroids: Mapping[str, Sequence[float]],
    single_classes: Sequence[str],
) -> dict[str, Any]:
    vec = extract_clean_endpoint_sr_vector(evidence)
    best_cls = "clean_normal"
    best_dist = float("inf")
    for cls in single_classes:
        if cls not in centroids:
            continue
        c = centroids[cls]
        dist = sum(abs(vec[i] - float(c[i])) for i in range(len(vec)))
        if dist < best_dist - 1e-9:
            best_dist = dist
            best_cls = cls
    pred_faults = [] if best_cls == "clean_normal" else [best_cls]
    return {
        "status": "predicted",
        "predicted_label": best_cls,
        "predicted_faults": pred_faults,
        "endpoint_sr_vector": [round(x, 4) for x in vec],
        "l1_distance_to_centroid": round(best_dist, 6),
    }


def predict_vla_diag_card(evidence: Mapping[str, Any]) -> dict[str, Any]:
    """Classify single, multi-fault, clean_normal, or insufficient_evidence from a blind Card."""
    probes = evidence.get("probes", {})
    pace = evidence.get("pace", {})

    missing_probes = [
        p for p in REQUIRED_ACTIVE_PROBES
        if probes.get(p, {}).get("status") != "evaluated"
    ]
    if missing_probes or pace.get("status") != "evaluated":
        return {
            "status": "insufficient_evidence",
            "predicted_label": "insufficient_evidence",
            "predicted_faults": [],
            "missing_channels": missing_probes + ([] if pace.get("status") == "evaluated" else ["Pace"]),
        }

    detected: list[str] = []
    rationale: dict[str, Any] = {}

    sigs = evidence.get("spatial_language_signatures", {})
    sig_rates = sigs.get("rates", {})
    aabb_rate = float(sig_rates.get("AABB", 0.0))
    aaaa_rate = float(sig_rates.get("AAAA", 0.0))

    c1_delta = float(probes["C1_spatial"].get("paired_delta_vs_s0") or 0.0)
    c1_sr = float(probes["C1_spatial"].get("strict_sr") or 0.0)
    c2_delta = float(probes["C2_rebind"].get("paired_delta_vs_s0") or 0.0)
    c2_shortcut = float(probes["C2_rebind"].get("default_shortcut_rate") or 0.0)

    # 1. Fixed spatial slot preference vs 2. Wrong counterfactual language target mapping (evaluated independently)
    is_fixed_slot = (aabb_rate >= 0.50) or (c1_delta <= -0.35 and c2_delta <= -0.30 and aaaa_rate < 0.50)
    if is_fixed_slot:
        detected.append("fixed_slot_preference")
        rationale["fixed_slot_preference"] = {"aabb_rate": aabb_rate, "c1_delta": c1_delta}
    if (aaaa_rate >= 0.50 or c2_shortcut >= 0.35 or c2_delta <= -0.40) and c1_sr >= 0.50 and aabb_rate < 0.50:
        detected.append("wrong_language_target_map")
        rationale["wrong_language_target_map"] = {
            "aaaa_rate": aaaa_rate,
            "c2_shortcut_G_old": c2_shortcut,
            "c2_delta": c2_delta,
            "c1_sr": c1_sr,
        }

    # 3 & 4. Exogenous vs Wrist camera corruption (decoupled via matched-area background control!)
    c4a_vs_bg = float(probes["C4a_exo_target_occl"].get("paired_delta_vs_matched_bg_ctrl") or 0.0)
    c4b_delta = float(probes["C4b_wrist_blackout"].get("paired_delta_vs_s0") or 0.0)
    if c4a_vs_bg <= -0.35:
        detected.append("wrist_camera_corruption")
        rationale["wrist_camera_corruption"] = {"c4a_delta_vs_bg_ctrl": c4a_vs_bg}
    if c4b_delta <= -0.35 and c4a_vs_bg > -0.25:
        detected.append("exo_camera_corruption")
        rationale["exo_camera_corruption"] = {"c4b_delta_vs_s0": c4b_delta, "c4a_delta_vs_bg_ctrl": c4a_vs_bg}

    # 5. Proprioceptive offset sensitivity
    c4c_delta = float(probes["C4c_proprio_offset"].get("paired_delta_vs_s0") or 0.0)
    if c4c_delta <= -0.35:
        detected.append("proprio_offset_sensitivity")
        rationale["proprio_offset_sensitivity"] = {"c4c_delta_vs_s0": c4c_delta}

    # 6. Stale action queue / disabled online replanning & 7. Premature release / missing slip recovery (independent)
    c3a_delta = float(probes["C3a_displacement"].get("paired_delta_vs_s0") or 0.0)
    c3b_funnel = evidence.get("failure_stage_attribution", {}).get("dynamic_slip_recovery_c3b", {})
    n_conf_drop = int(c3b_funnel.get("confirmed_drop", {}).get("k") or 0)
    regrasp_rate = c3b_funnel.get("regrasp_given_confirmed_drop", {}).get("rate")

    if c3a_delta <= -0.35:
        detected.append("stale_queue_no_replan")
        rationale["stale_queue_no_replan"] = {"c3a_delta_vs_s0": c3a_delta}
    if n_conf_drop >= 1 and regrasp_rate is not None and float(regrasp_rate) <= 0.25:
        detected.append("premature_open_no_slip_recovery")
        rationale["premature_open_no_slip_recovery"] = {
            "n_confirmed_drop": n_conf_drop,
            "regrasp_rate_given_drop": float(regrasp_rate),
            "c3a_delta_vs_s0": c3a_delta,
        }

    # 8. Decision latency / 20 Hz physical cadence stutter
    pace_drop_pp = float(pace.get("pace_drop_pp") or 0.0)
    frac_250 = float(pace.get("frac_over_250ms") or 0.0)
    starv = float(pace.get("queue_starvation_rate") or 0.0)
    if (frac_250 >= 0.50 and starv >= 0.20) or pace_drop_pp >= 25.0:
        detected.append("decision_latency_stutter")
        rationale["decision_latency_stutter"] = {
            "pace_drop_pp": pace_drop_pp,
            "frac_over_250ms": frac_250,
            "queue_starvation_rate": starv,
        }

    detected_sorted = sorted(set(detected))
    if not detected_sorted:
        label = "clean_normal"
    elif len(detected_sorted) == 1:
        label = detected_sorted[0]
    else:
        label = "multi_fault:" + "+".join(detected_sorted)

    return {
        "status": "predicted",
        "predicted_label": label,
        "predicted_faults": detected_sorted,
        "rationale": rationale,
    }


def run_blind_prediction(blind_evidence_path: Path, out_predictions_path: Path) -> dict[str, Any]:
    raw_bytes = blind_evidence_path.read_bytes()
    evidence_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    payload = json.loads(raw_bytes.decode("utf-8"))

    single_classes = list(payload["single_fault_classes"])
    centroids = fit_endpoint_sr_centroids(payload["dev_calibration_subjects"], single_classes)

    predictions: dict[str, Any] = {}
    for subj in payload["blind_eval_subjects"]:
        sid = str(subj["subject_id"])
        predictions[sid] = {
            "vla_diag_card": predict_vla_diag_card(subj),
            "endpoint_sr_baseline": predict_endpoint_sr_baseline(subj, centroids, single_classes),
        }

    out_obj = {
        "schema_version": "vla-diag-p0-5-blind-predictions-v1",
        "blind_evidence_sha256": evidence_sha256,
        "n_blind_subjects": len(predictions),
        "endpoint_sr_dev_centroids": {k: [round(x, 4) for x in v] for k, v in centroids.items()},
        "predictions": predictions,
    }
    out_predictions_path.write_text(
        json.dumps(out_obj, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return {
        "blind_evidence_sha256": evidence_sha256,
        "predictions_sha256": hashlib.sha256(out_predictions_path.read_bytes()).hexdigest(),
        "n_blind_subjects": len(predictions),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run blind fault classification on anonymized Diagnostic Cards.")
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    info = run_blind_prediction(args.evidence, args.output)
    print(json.dumps(info, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
