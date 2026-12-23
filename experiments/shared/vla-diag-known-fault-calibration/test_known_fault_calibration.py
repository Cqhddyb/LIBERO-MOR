from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from blind_predict import predict_vla_diag_card, run_blind_prediction
from calibration_spec_and_injector import MULTI_FAULT_SPECS, SINGLE_FAULT_CLASSES, active_fault_set
from unseal_and_score import unseal_and_score


def _mock_blind_card(
    *,
    aabb: float = 0.0,
    aaaa: float = 0.0,
    c1_sr: float = 1.0,
    c1_delta: float = 0.0,
    c2_delta: float = 0.0,
    c2_shortcut: float = 0.0,
    c3a_delta: float = 0.0,
    c3b_conf: int = 1,
    c3b_regrasp: float = 1.0,
    c4a_vs_bg: float = 0.0,
    c4b_delta: float = 0.0,
    c4c_delta: float = 0.0,
    pace_drop_pp: float = 0.0,
    frac_250: float = 0.0,
    starv: float = 0.0,
    untested: tuple[str, ...] = (),
    s0_sr: float = 1.0,
) -> dict:
    probes = {}
    for p in (
        "s0", "C1_spatial", "C2_rebind", "C3a_displacement", "C3b_grasp_slip",
        "C4a_exo_target_occl", "C4a_exo_bg_ctrl", "C4b_wrist_blackout", "C4c_proprio_offset",
    ):
        if p in untested:
            probes[p] = {"status": "untested"}
        else:
            probes[p] = {"status": "evaluated", "strict_sr": s0_sr, "paired_delta_vs_s0": 0.0}
    if "C1_spatial" not in untested:
        probes["C1_spatial"].update({"strict_sr": c1_sr, "paired_delta_vs_s0": c1_delta})
    if "C2_rebind" not in untested:
        probes["C2_rebind"].update({"paired_delta_vs_s0": c2_delta, "default_shortcut_rate": c2_shortcut})
    if "C3a_displacement" not in untested:
        probes["C3a_displacement"]["paired_delta_vs_s0"] = c3a_delta
    if "C4a_exo_target_occl" not in untested:
        probes["C4a_exo_target_occl"]["paired_delta_vs_matched_bg_ctrl"] = c4a_vs_bg
    if "C4b_wrist_blackout" not in untested:
        probes["C4b_wrist_blackout"]["paired_delta_vs_s0"] = c4b_delta
    if "C4c_proprio_offset" not in untested:
        probes["C4c_proprio_offset"]["paired_delta_vs_s0"] = c4c_delta

    pace = (
        {"status": "untested"}
        if "Pace" in untested
        else {
            "status": "evaluated",
            "pace_drop_pp": pace_drop_pp,
            "frac_over_250ms": frac_250,
            "queue_starvation_rate": starv,
        }
    )
    return {
        "dimensions": {},
        "probes": probes,
        "per_suite": {
            s: {"s0_clean": {"strict_sr": s0_sr}}
            for s in ("libero_spatial", "libero_object", "libero_goal", "libero_10")
        },
        "spatial_language_signatures": {"rates": {"AABB": aabb, "AAAA": aaaa}},
        "failure_stage_attribution": {
            "dynamic_slip_recovery_c3b": {
                "confirmed_drop": {"k": c3b_conf},
                "regrasp_given_confirmed_drop": {"rate": c3b_regrasp},
            }
        },
        "pace": pace,
    }


class TestKnownFaultBlindCalibration(unittest.TestCase):
    def test_fault_sets_and_multi_fault_separation(self) -> None:
        self.assertEqual(active_fault_set("clean_normal"), frozenset())
        for c in SINGLE_FAULT_CLASSES[1:]:
            self.assertEqual(active_fault_set(c), frozenset({c}))
        for mk, pair in MULTI_FAULT_SPECS.items():
            self.assertEqual(len(active_fault_set(mk)), 2)
            self.assertEqual(active_fault_set(mk), frozenset(pair))

    def test_abstention_when_active_probes_untested(self) -> None:
        card = _mock_blind_card(untested=("C1_spatial", "C2_rebind", "Pace"))
        pred = predict_vla_diag_card(card)
        self.assertEqual(pred["status"], "insufficient_evidence")
        self.assertEqual(pred["predicted_label"], "insufficient_evidence")

    def test_end_to_end_commitment_blind_predict_and_unseal_scoring(self) -> None:
        # Build synthetic blind evidence covering all 9 single classes + 1 multi-fault + 1 abstention
        configs = {
            "clean_normal": _mock_blind_card(),
            "fixed_slot_preference": _mock_blind_card(aabb=1.0, c1_sr=0.0, c1_delta=-1.0, c2_delta=-0.75),
            "wrong_language_target_map": _mock_blind_card(aaaa=1.0, c2_delta=-1.0, c2_shortcut=0.80, c1_sr=1.0),
            "exo_camera_corruption": _mock_blind_card(c4b_delta=-1.0, c4a_vs_bg=0.0),
            "wrist_camera_corruption": _mock_blind_card(c4a_vs_bg=-1.0),
            "proprio_offset_sensitivity": _mock_blind_card(c4c_delta=-1.0),
            "stale_queue_no_replan": _mock_blind_card(c3a_delta=-1.0, c3b_regrasp=1.0),
            "premature_open_no_slip_recovery": _mock_blind_card(c3b_conf=2, c3b_regrasp=0.0),
            "decision_latency_stutter": _mock_blind_card(pace_drop_pp=50.0, frac_250=1.0, starv=0.60),
        }
        dev_list = [
            {
                "dev_id": f"dev_{k}",
                "fault_key": k,
                "true_faults": [] if k == "clean_normal" else [k],
                "evidence": dict(v, subject_id=f"dev_{k}"),
            }
            for k, v in configs.items()
        ]
        blind_list = []
        key_subjects = {}
        for idx, (k, v) in enumerate(configs.items()):
            sid = f"subj_{idx:03d}"
            blind_list.append(dict(v, subject_id=sid))
            key_subjects[sid] = {
                "fault_key": k,
                "true_faults": [] if k == "clean_normal" else [k],
                "is_multi_fault": False,
                "is_abstention_control": False,
                "withheld_probes": [],
            }
        # Add 1 multi-fault subject (fixed_slot + no_slip_recovery) and 1 abstention subject
        sid_m = "subj_multi"
        blind_list.append(
            dict(
                _mock_blind_card(aabb=1.0, c1_sr=0.0, c1_delta=-1.0, c2_delta=-0.75, c3b_conf=2, c3b_regrasp=0.0),
                subject_id=sid_m,
            )
        )
        key_subjects[sid_m] = {
            "fault_key": "multi__fixed_slot_AND_no_slip_recovery",
            "true_faults": sorted(["fixed_slot_preference", "premature_open_no_slip_recovery"]),
            "is_multi_fault": True,
            "is_abstention_control": False,
            "withheld_probes": [],
        }
        sid_a = "subj_abstain"
        blind_list.append(dict(_mock_blind_card(untested=("C1_spatial", "Pace")), subject_id=sid_a))
        key_subjects[sid_a] = {
            "fault_key": "stale_queue_no_replan",
            "true_faults": ["stale_queue_no_replan"],
            "is_multi_fault": False,
            "is_abstention_control": True,
            "withheld_probes": ["C1_spatial", "Pace"],
        }

        with tempfile.TemporaryDirectory() as td:
            tpath = Path(td)
            ev_path = tpath / "blind_evidence.json"
            key_path = tpath / "ground_truth_key.json"
            ev_path.write_text(
                json.dumps({
                    "schema_version": "vla-diag-p0-5-blind-evidence-v1",
                    "single_fault_classes": list(SINGLE_FAULT_CLASSES),
                    "dev_calibration_subjects": dev_list,
                    "blind_eval_subjects": blind_list,
                }),
                encoding="utf-8",
            )
            key_path.write_text(json.dumps({"subjects": key_subjects}), encoding="utf-8")
            (tpath / "commitment.json").write_text(
                json.dumps({
                    "blind_evidence_sha256": hashlib.sha256(ev_path.read_bytes()).hexdigest(),
                    "ground_truth_key_sha256": hashlib.sha256(key_path.read_bytes()).hexdigest(),
                    "n_dev_subjects": len(dev_list),
                    "total_episodes_executed": 100,
                }),
                encoding="utf-8",
            )

            run_blind_prediction(ev_path, tpath / "blind_predictions.json")
            summary = unseal_and_score(tpath, key_path, publish_unsealed_key=False)

            self.assertEqual(summary["single_fault_and_clean_benchmark"]["vla_diag_card"]["exact_accuracy"], 1.0)
            self.assertEqual(summary["single_fault_and_clean_benchmark"]["vla_diag_card"]["normal_negative_control_fpr"], 0.0)
            # All 9 subjects had identical s0_sr=1.0, so endpoint-SR-only baseline gets only 1/9!
            self.assertAlmostEqual(
                summary["single_fault_and_clean_benchmark"]["endpoint_sr_only_baseline"]["exact_accuracy"],
                1.0 / 9.0,
                places=5,
            )
            self.assertEqual(summary["multi_fault_compound_benchmark"]["vla_diag_card"]["exact_fault_set_accuracy"], 1.0)
            self.assertEqual(summary["insufficient_evidence_abstention_benchmark"]["vla_diag_card_abstention_recall"], 1.0)
            self.assertTrue((tpath / "figure3_blind_calibration_confusion.svg").is_file())


if __name__ == "__main__":
    unittest.main()
