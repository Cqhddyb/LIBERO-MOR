import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import extension_bank_gate as gate


class ExtensionBankGate(unittest.TestCase):
    def test_existing_receipts_form_a_physical_only_gate(self):
        result = gate.build_gate()
        gate.validate_gate(result)
        self.assertEqual(result["bank"]["scene_graphs"], 180)
        self.assertEqual(result["bank"]["matched_starts"], 900)
        self.assertEqual(result["bank"]["scene_tasks"], 1080)
        self.assertEqual(result["bank"]["requests"], 5400)
        self.assertEqual(result["positive_control_gate"]["strict"], 348)
        self.assertEqual(result["positive_control_gate"]["strict20"], 345)
        self.assertIsNone(result["learned_policy_score"])
        self.assertEqual(result["policy_runs"], 0)

    def test_gate_rejects_learned_score_claim(self):
        result = gate.build_gate()
        result["learned_policy_score"] = 1.0
        with self.assertRaises(ValueError):
            gate.validate_gate(result)

    def test_candidate_artifact_is_bound_to_generated_bank(self):
        candidate = json.loads(
            (Path(__file__).resolve().parent / "candidate.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(candidate["status"], "candidate")
        self.assertEqual(candidate["policy_runs"], 0)
        self.assertEqual(candidate["verified_physical_starts"], 0)


if __name__ == "__main__":
    unittest.main()
