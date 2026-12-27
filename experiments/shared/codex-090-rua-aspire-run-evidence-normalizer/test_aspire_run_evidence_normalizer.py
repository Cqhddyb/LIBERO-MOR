import json
import tempfile
import unittest
from pathlib import Path

import aspire_run_evidence_normalizer as n


class AspireRunEvidenceNormalizerTests(unittest.TestCase):
    def _write_run(self, root: Path, *, sealed: bool = False) -> tuple[Path, Path, Path, Path]:
        (root / "behavior").mkdir(parents=True, exist_ok=True)
        plan = {
            "protocol": "transfer",
            "phase": "exam",
            "scene": "supermarket",
            "target": "B1",
            "seed": 0,
        }
        if sealed:
            plan["source_task"] = "libero_object/task_7"
        (root / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
        (root / "report.json").write_text(json.dumps({"done": True, "success": True, "score": 1.0}), encoding="utf-8")
        (root / "model-usage.json").write_text(
            json.dumps({"by_source": {"gateway": {"requests": 2}, "policy": {"requests": 3}}}),
            encoding="utf-8",
        )
        (root / "behavior" / "frozen-manifest.sha256").write_text("abc  skill.py\n", encoding="utf-8")
        condition = root.parent / "condition.json"
        condition.write_text(
            json.dumps({
                "condition_id": "clean",
                "seed": 0,
                "paired_clean_id": "clean-seed-0",
                "hidden_from_policy": True,
            }),
            encoding="utf-8",
        )
        checker = root.parent / "checker.json"
        checker.write_text(json.dumps({"status": "passed"}), encoding="utf-8")
        replay = root.parent / "replay.json"
        replay.write_text(json.dumps({"status": "passed"}), encoding="utf-8")
        return condition, checker, replay, root

    def test_aspire_artifacts_are_normalized_without_importing_official_score(self):
        with tempfile.TemporaryDirectory() as tmp:
            condition, checker, replay, run = self._write_run(Path(tmp) / "run")
            receipt = n.normalize_run(
                run,
                condition_receipt=condition,
                checker_receipt=checker,
                replay_receipt=replay,
                expected_protocol="transfer",
                expected_phase="exam",
                expected_scene="supermarket",
                expected_target="B1",
            )
            n.validate_receipt(receipt)
            self.assertEqual(receipt["status"], "ready_for_vla_diag_scoring")
            self.assertTrue(receipt["official_evidence"]["official_declarations"]["official_success_declared"])
            self.assertTrue(receipt["official_evidence"]["official_declarations"]["official_score_present"])
            self.assertFalse(receipt["score_boundary"]["official_score_imported"])
            self.assertFalse(receipt["score_boundary"]["vla_diag_score_emitted"])
            self.assertEqual(receipt["physical_trials"], 0)
            self.assertEqual(receipt["model_scores"], 0)
            self.assertEqual(receipt["run_identity"]["target"], "B1")

    def test_missing_condition_or_independent_gates_stays_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, _, _, run = self._write_run(Path(tmp) / "run")
            receipt = n.normalize_run(run)
            self.assertEqual(receipt["status"], "evidence_incomplete")
            self.assertIn("host condition receipt missing", receipt["errors"])
            condition = Path(tmp) / "condition.json"
            condition.write_text(json.dumps({
                "condition_id": "vision_occlusion",
                "seed": 0,
                "paired_clean_id": "clean-seed-0",
                "hidden_from_policy": True,
            }), encoding="utf-8")
            receipt = n.normalize_run(run, condition_receipt=condition)
            self.assertEqual(receipt["status"], "ready_for_independent_checker")
            self.assertFalse(receipt["independent_gates"]["candidate_score_eligible"])

    def test_sealed_task_is_rejected_and_never_score_eligible(self):
        with tempfile.TemporaryDirectory() as tmp:
            condition, checker, replay, run = self._write_run(Path(tmp) / "run", sealed=True)
            receipt = n.normalize_run(run, condition_receipt=condition, checker_receipt=checker, replay_receipt=replay)
            self.assertEqual(receipt["status"], "rejected")
            self.assertTrue(receipt["sealed_holdout_touched"])
            self.assertTrue(receipt["sealed_holdout_hits"])
            self.assertFalse(receipt["independent_gates"]["candidate_score_eligible"])

    def test_digest_detects_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            condition, checker, replay, run = self._write_run(Path(tmp) / "run")
            receipt = n.normalize_run(run, condition_receipt=condition, checker_receipt=checker, replay_receipt=replay)
            receipt["status"] = "rejected"
            with self.assertRaises(n.NormalizationError):
                n.validate_receipt(receipt)


if __name__ == "__main__":
    unittest.main()

