from __future__ import annotations

from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import repair_depth_classifier as classifier  # noqa: E402


class RepairDepthClassifierTests(unittest.TestCase):
    @staticmethod
    def _make_outcome(outcome_id: str, *, s2: float, s3: float, drop: float = 2.0, engineering: float | None = None, trial_count: int = 10) -> dict:
        row = {
            "outcome_id": outcome_id,
            "model_id": "fixture-model",
            "capability_id": "C1-1",
            "pair_id": f"pair-{outcome_id}",
            "exposure_ledger_sha256": "a" * 64,
            "budget_hash": "b" * 64,
            "train_eval_split_sha256": "c" * 64,
            "sr_clean": 0.80,
            "sr_s1_ctrl": 0.20,
            "sr_s2": s2,
            "sr_s3": s3,
            "clean_drop_pp": drop,
            "equal_training_exposure": True,
            "train_eval_disjoint": True,
            "condition_hidden_from_policy": True,
            "trial_count": trial_count,
        }
        if engineering is not None:
            row["sr_engineering"] = engineering
        return row

    def test_interface_fixable(self):
        result = classifier.classify_repair_outcome(
            self._make_outcome("eng", s2=0.30, s3=0.30, engineering=0.70)
        )
        self.assertEqual(result["verdict"], "Interface-Fixable")
        self.assertAlmostEqual(result["r_eng"], 0.8333333333, places=6)

    def test_d0_surface_dr_gap(self):
        result = classifier.classify_repair_outcome(self._make_outcome("d0", s2=0.65, s3=0.65))
        self.assertEqual(result["verdict"], "D0_Surface_DR_Gap")
        self.assertGreaterEqual(result["r_s2"], 0.70)

    def test_d1_data_recoverable_gap(self):
        result = classifier.classify_repair_outcome(self._make_outcome("d1", s2=0.50, s3=0.65))
        self.assertEqual(result["verdict"], "D1_Data-Recoverable_Gap")
        self.assertLess(result["r_s2"], 0.70)
        self.assertGreaterEqual(result["r_s3"], 0.70)

    def test_partial_recovery_is_not_forced_binary(self):
        result = classifier.classify_repair_outcome(self._make_outcome("partial", s2=0.45, s3=0.50))
        self.assertEqual(result["verdict"], "Partial_Recovery")

    def test_d2_hard_boundary_on_low_s3(self):
        result = classifier.classify_repair_outcome(self._make_outcome("d2", s2=0.40, s3=0.45))
        self.assertEqual(result["verdict"], "D2_Intrinsic_Model_Hard_Boundary")

    def test_d2_hard_boundary_on_clean_retention_redline(self):
        result = classifier.classify_repair_outcome(self._make_outcome("d2drop", s2=0.70, s3=0.80, drop=5.1))
        self.assertEqual(result["verdict"], "D2_Intrinsic_Model_Hard_Boundary")

    def test_equal_budget_and_split_are_mandatory(self):
        row = self._make_outcome("bad", s2=0.50, s3=0.65)
        row["equal_training_exposure"] = False
        with self.assertRaises(classifier.RepairClassifierError):
            classifier.classify_repair_outcome(row)

    def test_sealed_task_is_rejected(self):
        row = self._make_outcome("sealed", s2=0.50, s3=0.65)
        row["task_suite"] = "libero_object"
        row["task_id"] = 7
        with self.assertRaises(classifier.RepairClassifierError):
            classifier.classify_repair_outcome(row)

    def test_report_is_score_free_and_hash_bound(self):
        report = classifier.build_report([
            self._make_outcome("d1", s2=0.50, s3=0.65, trial_count=3),
            self._make_outcome("d2", s2=0.40, s3=0.45, trial_count=4),
        ])
        self.assertEqual(report["class_counts"]["D1_Data-Recoverable_Gap"], 1)
        self.assertEqual(report["class_counts"]["D2_Intrinsic_Model_Hard_Boundary"], 1)
        self.assertEqual(report["physical_trials"], 7)
        self.assertFalse(report["architecture_vs_exposure_claim_allowed"])
        self.assertTrue(classifier.validate_report(report))

    def test_zero_denominator_is_rejected(self):
        row = self._make_outcome("zero", s2=0.5, s3=0.6)
        row["sr_s1_ctrl"] = row["sr_clean"]
        with self.assertRaises(classifier.RepairClassifierError):
            classifier.classify_repair_outcome(row)


if __name__ == "__main__":
    unittest.main()


