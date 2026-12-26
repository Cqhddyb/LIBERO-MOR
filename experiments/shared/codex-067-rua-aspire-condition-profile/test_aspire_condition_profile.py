import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from aspire_condition_profile import (  # noqa: E402
    CONDITION_SPECS,
    ProfileError,
    SCORE_BOUNDARY,
    build_receipt,
    compile_profile,
    validate_profile,
)


class AspireConditionProfileTest(unittest.TestCase):
    def test_compiles_paired_lifecycle_rows_and_adds_clean_reference(self):
        profile = compile_profile(
            scene="supermarket",
            target="A1",
            seeds=[0],
            conditions=["vision_occlusion", "action_delay"],
        )
        self.assertEqual(profile["request"]["conditions_requested"], ["vision_occlusion", "action_delay"])
        self.assertEqual(profile["request"]["conditions_effective"], ["clean", "vision_occlusion", "action_delay"])
        self.assertEqual(profile["row_count"], 9)  # 3 conditions x playground/direct/transfer
        rows = profile["rows"]
        self.assertTrue(all(row["fault_label_hidden_from_policy"] for row in rows))
        self.assertTrue(all(row["score_eligible"] is False for row in rows if row["phase"] == "playground"))
        exams = [row for row in rows if row["phase"] == "exam"]
        self.assertTrue(all("cpu_no_render_replay" in row["requires"] for row in exams))
        self.assertTrue(all("source_exam_dependency" in row["requires"] for row in exams if row["protocol"] == "transfer"))

    def test_condition_boundaries_are_explicit(self):
        profile = compile_profile(
            scene="supermarket", target="A1", seeds=[0],
            conditions=["proprio_dropout", "environment_intervention", "ood_unseen_object"],
            include_playground=False, include_transfer_exam=False,
        )
        rows = {row["condition"]: row for row in profile["rows"]}
        self.assertEqual(rows["proprio_dropout"]["condition_boundary"], "observation")
        self.assertEqual(rows["environment_intervention"]["condition_boundary"], "world")
        self.assertTrue(rows["ood_unseen_object"]["ood"])
        self.assertEqual(rows["ood_unseen_object"]["condition_injection"], "held_out_object_identity")

    def test_invalid_condition_and_unpaired_tamper_fail_closed(self):
        with self.assertRaises(ProfileError):
            compile_profile(scene="supermarket", target="A1", seeds=[0], conditions=["not_a_condition"])
        profile = compile_profile(
            scene="supermarket", target="A1", seeds=[0], conditions=["action_delay"],
            include_playground=False, include_transfer_exam=False,
        )
        profile["rows"] = [row for row in profile["rows"] if row["condition"] != "clean"]
        profile["row_count"] = len(profile["rows"])
        with self.assertRaises(ProfileError):
            validate_profile(profile)

    def test_exam_requires_all_admission_evidence(self):
        profile = compile_profile(
            scene="supermarket", target="A1", seeds=[0], conditions=["clean"],
            include_playground=False, include_transfer_exam=False,
        )
        exam = profile["rows"][0]
        exam["requires"].remove("strict20")
        with self.assertRaises(ProfileError):
            validate_profile(profile)

    def test_receipt_is_score_free_and_preserves_holdout_boundary(self):
        profile = compile_profile(
            scene="supermarket", target="A1", seeds=[0], conditions=["clean"],
            include_playground=False, include_transfer_exam=False,
        )
        receipt = build_receipt(profile)
        self.assertEqual(receipt["physical_trials"], 0)
        self.assertEqual(receipt["model_scores"], 0)
        self.assertFalse(receipt["official_score_imported"])
        self.assertEqual(receipt["score_boundary"], SCORE_BOUNDARY)
        self.assertFalse(receipt["sealed_holdout_touched"])


if __name__ == "__main__":
    unittest.main()
