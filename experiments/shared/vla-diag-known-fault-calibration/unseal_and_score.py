#!/usr/bin/env python3
"""Verify cryptographic commitment, unseal blind ground-truth key, and score P0-5 calibration.

Outputs:
- `calibration_summary.json` (Exact Accuracy, Macro-F1, 9x9 Confusion Matrix, Normal Negative-Control
  False Positive Rate, Abstention Rate, Multi-Fault Exact-Set & Jaccard Recall, vs Endpoint-SR Baseline,
  plus 40-episode pure-CPU kinematic/contact spot-check summary)
- `confusion_matrix_9x9.csv`
- `figure3_blind_calibration_confusion.svg` (Figure 3 in EXPERIMENT_PLAN.md Sec 6)
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import shutil
from typing import Any, Mapping, Sequence


def compute_multiclass_metrics(
    y_true: Sequence[str],
    y_pred: Sequence[str],
    classes: Sequence[str],
) -> dict[str, Any]:
    assert len(y_true) == len(y_pred)
    n = len(y_true)
    all_pred_labels = list(classes) + (["insufficient_evidence", "multi_fault_pred"] if any(p not in classes for p in y_pred) else [])
    matrix: dict[str, dict[str, int]] = {
        t: {p: 0 for p in all_pred_labels}
        for t in classes
    }
    correct = 0
    abstained = 0
    for t, p in zip(y_true, y_pred):
        col = p if p in matrix[t] else ("insufficient_evidence" if p == "insufficient_evidence" else "multi_fault_pred")
        if col not in matrix[t]:
            for row_d in matrix.values():
                row_d[col] = 0
        matrix[t][col] += 1
        if p == "insufficient_evidence":
            abstained += 1
        elif p == t:
            correct += 1

    per_class: dict[str, dict[str, float]] = {}
    f1_vals: list[float] = []
    for c in classes:
        tp = matrix[c].get(c, 0)
        fp = sum(matrix[other].get(c, 0) for other in classes if other != c)
        fn = sum(v for k, v in matrix[c].items() if k != c)
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2.0 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        per_class[c] = {
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "precision": round(prec, 6),
            "recall": round(rec, 6),
            "f1": round(f1, 6),
        }
        f1_vals.append(f1)

    n_clean = sum(1 for t in y_true if t == "clean_normal")
    clean_false_alarms = sum(1 for t, p in zip(y_true, y_pred) if t == "clean_normal" and p not in ("clean_normal", "insufficient_evidence"))

    return {
        "n_subjects": n,
        "exact_accuracy": round(correct / max(1, n), 6),
        "macro_f1": round(sum(f1_vals) / max(1, len(f1_vals)), 6),
        "normal_negative_control_fpr": round(clean_false_alarms / max(1, n_clean), 6),
        "clean_false_alarms": clean_false_alarms,
        "clean_total": n_clean,
        "abstention_count": abstained,
        "abstention_rate": round(abstained / max(1, n), 6),
        "per_class": per_class,
        "confusion_matrix": matrix,
    }


def score_multi_fault_subjects(
    multi_items: Sequence[tuple[Sequence[str], Mapping[str, Any]]],
) -> dict[str, Any]:
    if not multi_items:
        return {"n_subjects": 0}
    exact_set = 0
    jaccards: list[float] = []
    recalls: list[float] = []
    forced_single = 0
    for true_set_seq, pred_block in multi_items:
        tset = set(true_set_seq)
        pset = set(pred_block.get("predicted_faults", ()))
        if pset == tset:
            exact_set += 1
        if len(pset) == 1:
            forced_single += 1
        union = len(tset | pset)
        jaccards.append(len(tset & pset) / max(1, union))
        recalls.append(len(tset & pset) / max(1, len(tset)))
    n = len(multi_items)
    return {
        "n_subjects": n,
        "exact_fault_set_accuracy": round(exact_set / n, 6),
        "mean_jaccard_similarity": round(sum(jaccards) / n, 6),
        "mean_component_fault_recall": round(sum(recalls) / n, 6),
        "collapsed_to_single_fault_rate": round(forced_single / n, 6),
    }


def render_confusion_matrix_svg(
    card_metrics: Mapping[str, Any],
    sr_metrics: Mapping[str, Any],
    classes: Sequence[str],
    out_svg: Path,
) -> None:
    short_names = {
        "clean_normal": "Clean",
        "fixed_slot_preference": "FixedSlot",
        "wrong_language_target_map": "WrongLang",
        "exo_camera_corruption": "ExoCam",
        "wrist_camera_corruption": "WristCam",
        "proprio_offset_sensitivity": "Proprio",
        "stale_queue_no_replan": "StaleQ",
        "premature_open_no_slip_recovery": "NoSlipRec",
        "decision_latency_stutter": "Latency",
    }
    n_c = len(classes)
    cell = 38
    pad_left = 105
    pad_top = 86
    panel_w = pad_left + n_c * cell + 35
    width = panel_w * 2 + 20
    height = pad_top + n_c * cell + 64

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        '<text x="20" y="26" font-family="sans-serif" font-size="15" font-weight="bold" fill="#111111">'
        'Figure 3: Known-Fault Blind Calibration Confusion Matrix — VLA-Diag Card vs Endpoint-SR Baseline</text>',
    ]
    panels = [
        (0, f"VLA-Diag Card (Acc={100*card_metrics['exact_accuracy']:.1f}%, Macro-F1={card_metrics['macro_f1']:.3f})", card_metrics["confusion_matrix"], "#1b7837"),
        (panel_w, f"Endpoint-SR Only (Acc={100*sr_metrics['exact_accuracy']:.1f}%, Macro-F1={sr_metrics['macro_f1']:.3f})", sr_metrics["confusion_matrix"], "#b2182b"),
    ]
    for x0, title, mat, hue in panels:
        lines.append(f'<text x="{x0 + 20}" y="52" font-family="sans-serif" font-size="12" font-weight="bold" fill="#222222">{title}</text>')
        for j, c_col in enumerate(classes):
            cx = x0 + pad_left + j * cell + cell // 2
            lbl = short_names.get(c_col, c_col[:7])
            lines.append(
                f'<text x="{cx}" y="{pad_top - 8}" font-family="sans-serif" font-size="9" text-anchor="end" '
                f'transform="rotate(-35 {cx} {pad_top - 8})" fill="#333333">{lbl}</text>'
            )
        for i, c_row in enumerate(classes):
            ry = pad_top + i * cell
            rlbl = short_names.get(c_row, c_row[:8])
            lines.append(
                f'<text x="{x0 + pad_left - 6}" y="{ry + 23}" font-family="sans-serif" font-size="10" text-anchor="end" fill="#222222">{rlbl}</text>'
            )
            row_tot = max(1, sum(mat[c_row].values()))
            for j, c_col in enumerate(classes):
                cx = x0 + pad_left + j * cell
                cnt = int(mat[c_row].get(c_col, 0))
                frac = cnt / row_tot
                if cnt == 0:
                    fill = "#f8f9fa"
                    op = "1.0"
                    tcol = "#adb5bd"
                else:
                    fill = hue if i == j else "#d95f02"
                    op = f"{0.20 + 0.72 * frac:.2f}"
                    tcol = "#111111"
                lines.append(
                    f'<rect x="{cx}" y="{ry}" width="{cell - 2}" height="{cell - 2}" rx="3" fill="{fill}" fill-opacity="{op}" stroke="#dee2e6" stroke-width="1"/>'
                )
                lines.append(
                    f'<text x="{cx + (cell - 2)//2}" y="{ry + 23}" font-family="sans-serif" font-size="11" font-weight="bold" text-anchor="middle" fill="{tcol}">{cnt}</text>'
                )
    lines.append("</svg>")
    out_svg.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def unseal_and_score(
    out_dir: Path,
    sealed_key_path: Path,
    *,
    publish_unsealed_key: bool = True,
) -> dict[str, Any]:
    commit_path = out_dir / "commitment.json"
    evidence_path = out_dir / "blind_evidence.json"
    pred_path = out_dir / "blind_predictions.json"
    spot_path = out_dir / "cpu_contact_first_grasp_spotcheck.json"

    commitment = json.loads(commit_path.read_text(encoding="utf-8"))
    actual_ev_sha = hashlib.sha256(evidence_path.read_bytes()).hexdigest()
    actual_key_sha = hashlib.sha256(sealed_key_path.read_bytes()).hexdigest()
    if actual_ev_sha != commitment["blind_evidence_sha256"]:
        raise AssertionError(f"Blind evidence SHA mismatch: {actual_ev_sha} != {commitment['blind_evidence_sha256']}")
    if actual_key_sha != commitment["ground_truth_key_sha256"]:
        raise AssertionError(f"Ground-truth key SHA mismatch: {actual_key_sha} != {commitment['ground_truth_key_sha256']}")

    preds_payload = json.loads(pred_path.read_text(encoding="utf-8"))
    if preds_payload["blind_evidence_sha256"] != actual_ev_sha:
        raise AssertionError("Predictions were not generated from the committed blind_evidence.json")

    evidence_payload = json.loads(evidence_path.read_text(encoding="utf-8"))
    classes = list(evidence_payload["single_fault_classes"])
    key_payload = json.loads(sealed_key_path.read_text(encoding="utf-8"))

    if publish_unsealed_key:
        pub_key = out_dir / "unsealed_ground_truth_key.json"
        if sealed_key_path.resolve() != pub_key.resolve():
            shutil.copyfile(sealed_key_path, pub_key)

    y_true_single: list[str] = []
    y_pred_card_single: list[str] = []
    y_pred_sr_single: list[str] = []

    multi_card_pairs: list[tuple[list[str], Mapping[str, Any]]] = []
    multi_sr_pairs: list[tuple[list[str], Mapping[str, Any]]] = []

    abstain_ctrl_total = 0
    abstain_ctrl_card_abstained = 0
    abstain_ctrl_sr_hallucinated = 0

    for sid, truth in sorted(key_payload["subjects"].items()):
        p_entry = preds_payload["predictions"][sid]
        p_card = p_entry["vla_diag_card"]
        p_sr = p_entry["endpoint_sr_baseline"]

        if truth["is_abstention_control"]:
            abstain_ctrl_total += 1
            if p_card["status"] == "insufficient_evidence":
                abstain_ctrl_card_abstained += 1
            if p_sr["status"] == "predicted":
                abstain_ctrl_sr_hallucinated += 1
        elif truth["is_multi_fault"]:
            multi_card_pairs.append((truth["true_faults"], p_card))
            multi_sr_pairs.append((truth["true_faults"], p_sr))
        else:
            y_true_single.append(str(truth["fault_key"]))
            y_pred_card_single.append(str(p_card["predicted_label"]))
            y_pred_sr_single.append(str(p_sr["predicted_label"]))

    card_single = compute_multiclass_metrics(y_true_single, y_pred_card_single, classes)
    sr_single = compute_multiclass_metrics(y_true_single, y_pred_sr_single, classes)
    card_multi = score_multi_fault_subjects(multi_card_pairs)
    sr_multi = score_multi_fault_subjects(multi_sr_pairs)

    spot_summary = json.loads(spot_path.read_text(encoding="utf-8")) if spot_path.is_file() else None

    # Write 9x9 confusion matrix CSV
    csv_path = out_dir / "confusion_matrix_9x9.csv"
    all_cols = list(next(iter(card_single["confusion_matrix"].values())).keys())
    with csv_path.open("w", encoding="utf-8", newline="\n") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["true_fault \\ predicted", *all_cols])
        for c in classes:
            w.writerow([c, *(card_single["confusion_matrix"][c].get(col, 0) for col in all_cols)])

    render_confusion_matrix_svg(card_single, sr_single, classes, out_dir / "figure3_blind_calibration_confusion.svg")

    summary = {
        "schema_version": "vla-diag-p0-5-calibration-summary-v1",
        "commitment_verified": True,
        "blind_evidence_sha256": actual_ev_sha,
        "ground_truth_key_sha256": actual_key_sha,
        "predictions_sha256": hashlib.sha256(pred_path.read_bytes()).hexdigest(),
        "sealed_holdout_touched": False,
        "denominators": {
            "dev_subjects": commitment["n_dev_subjects"],
            "blind_single_fault_and_clean_subjects": len(y_true_single),
            "blind_multi_fault_subjects": len(multi_card_pairs),
            "blind_withheld_probe_abstention_subjects": abstain_ctrl_total,
            "blind_total_subjects": len(key_payload["subjects"]),
            "total_physical_episodes_executed": commitment["total_episodes_executed"],
        },
        "single_fault_and_clean_benchmark": {
            "vla_diag_card": card_single,
            "endpoint_sr_only_baseline": sr_single,
            "accuracy_gain_over_endpoint_sr_pp": round(
                100.0 * (card_single["exact_accuracy"] - sr_single["exact_accuracy"]), 2
            ),
            "macro_f1_gain_over_endpoint_sr": round(
                card_single["macro_f1"] - sr_single["macro_f1"], 6
            ),
        },
        "multi_fault_compound_benchmark": {
            "vla_diag_card": card_multi,
            "endpoint_sr_only_baseline": sr_multi,
        },
        "insufficient_evidence_abstention_benchmark": {
            "n_withheld_probe_subjects": abstain_ctrl_total,
            "vla_diag_card_abstention_recall": round(
                abstain_ctrl_card_abstained / max(1, abstain_ctrl_total), 6
            ),
            "endpoint_sr_baseline_forced_guess_rate": round(
                abstain_ctrl_sr_hallucinated / max(1, abstain_ctrl_total), 6
            ),
        },
        "cpu_kinematic_and_contact_spotcheck": (
            {k: v for k, v in spot_summary.items() if k != "samples"}
            if spot_summary is not None
            else None
        ),
    }
    (out_dir / "calibration_summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify commitment, unseal key, and score P0-5 blind calibration.")
    parser.add_argument("--out-dir", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--sealed-key", type=Path, required=True)
    args = parser.parse_args()
    res = unseal_and_score(args.out_dir, args.sealed_key)
    print(json.dumps({
        "commitment_verified": res["commitment_verified"],
        "card_accuracy": res["single_fault_and_clean_benchmark"]["vla_diag_card"]["exact_accuracy"],
        "card_macro_f1": res["single_fault_and_clean_benchmark"]["vla_diag_card"]["macro_f1"],
        "sr_baseline_accuracy": res["single_fault_and_clean_benchmark"]["endpoint_sr_only_baseline"]["exact_accuracy"],
        "multi_fault_exact_set": res["multi_fault_compound_benchmark"]["vla_diag_card"]["exact_fault_set_accuracy"],
        "abstention_recall": res["insufficient_evidence_abstention_benchmark"]["vla_diag_card_abstention_recall"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
