"""Contract gate for the documented RoboRSIBench ASPIRE integration."""
from __future__ import annotations

import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parent
CONTRACT = json.loads((ROOT / "contract.json").read_text(encoding="utf-8-sig"))


class AspireAdmissionContractTests(unittest.TestCase):
    def test_official_entrypoint_and_revision_are_pinned(self):
        official = CONTRACT["official_upstream"]
        self.assertEqual(official["policy_entrypoint"], "policy.py")
        self.assertEqual(official["policy_base_class"], "Policy(BasePolicy)")
        self.assertRegex(official["revision"], r"^[0-9a-f]{40}$")

    def test_playground_and_exam_have_non_overlapping_lifecycle(self):
        phases = CONTRACT["phase_contract"]
        self.assertTrue(phases["playground"]["reset_allowed"])
        self.assertTrue(phases["playground"]["skill_write_allowed"])
        self.assertFalse(phases["exam"]["reset_allowed"])
        self.assertFalse(phases["exam"]["skill_write_allowed"])
        self.assertFalse(phases["playground"]["score_in_vla_diag_leaderboard"])
        self.assertTrue(phases["exam"]["score_in_vla_diag_leaderboard"])

    def test_declaration_is_not_the_score(self):
        mapping = CONTRACT["api_mapping"]
        self.assertEqual(mapping["api.done"]["score_effect"], "never_sufficient_alone")
        self.assertEqual(mapping["api.give_up"]["score_effect"], "never_sufficient_alone")
        self.assertEqual(
            CONTRACT["score_boundary"]["autonomous_success"],
            "agent_done AND independent_vla_diag_check",
        )

    def test_actions_preserve_execution_receipt_fields(self):
        fields = CONTRACT["api_mapping"]["api.action"]["preserve"]
        self.assertEqual(
            fields,
            ["requested_steps", "admitted_steps", "executed_steps", "budget_after", "observation_ref"],
        )

    def test_model_usage_has_gateway_and_policy_boundaries(self):
        mapping = CONTRACT["api_mapping"]
        self.assertEqual(mapping["api.model.open"]["vla_diag_owner"], "gateway")
        self.assertEqual(mapping["api.model.request"]["vla_diag_owner"], "policy")
        self.assertIn("provider_request_id", mapping["api.model.request.attempt"]["preserve"])

    def test_sealed_holdout_remains_rejected(self):
        self.assertEqual(CONTRACT["sealed_tasks"], {"suite": "libero_object", "task_ids": [7, 8, 9]})
        self.assertIn("sealed_holdout_untouched", CONTRACT["admission_gates"])

    def test_no_score_is_claimed_before_physical_admission(self):
        boundary = CONTRACT["score_boundary"]
        self.assertFalse(boundary["official_roborsibench_score_imported"])
        self.assertFalse(boundary["native_vla_leaderboard"])
        self.assertEqual(boundary["physical_trials"], 0)
        self.assertEqual(boundary["model_scores"], 0)


if __name__ == "__main__":
    unittest.main()
