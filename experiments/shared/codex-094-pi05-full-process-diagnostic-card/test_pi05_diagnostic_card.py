import json
import tempfile
import unittest
from pathlib import Path

import pi05_diagnostic_card as card


class Pi05DiagnosticCardTests(unittest.TestCase):
    def _checker(self):
        return {
            "protocol": card.CHECKER_PROTOCOL,
            "physical_trials": 0,
            "model_scores": 0,
            "official_score_imported": False,
            "sealed_holdout_touched": False,
            "terminal_state_exact_rows": 2,
            "rows": [
                {"variant_id": "a", "paired_variant_id": "a", "suite": "libero_object", "condition": "clean", "task_name": "x", "goal_first": 3, "first_grasp": {}, "terminal_state_exact": True, "max_steps": 40, "trace_steps": 40, "semantics": {}, "score": {"strict": False, "strict20": None, "relaxed": False, "weak": True}},
                {"variant_id": "b", "paired_variant_id": "b", "suite": "libero_object", "condition": "perturbed", "task_name": "x", "goal_first": 4, "first_grasp": {}, "terminal_state_exact": True, "max_steps": 40, "trace_steps": 40, "semantics": {}, "score": {"strict": True, "strict20": True, "relaxed": True, "weak": True}},
            ],
        }

    def test_builds_card_without_importing_official_success(self):
        out = card.build_card(self._checker(), {"observed_success": {"rate": 1.0, "denominator": 2}})
        card.validate_card(out)
        self.assertEqual(out["scores"]["strict"]["successes"], 1)
        self.assertEqual(out["scores"]["weak"]["rate"], 1.0)
        self.assertEqual(out["official_evidence"]["observed_success"]["rate"], 1.0)
        self.assertFalse(out["independent_gates"]["candidate_score_eligible"])
        self.assertEqual(out["physical_trials"], 0)

    def test_right_censoring_does_not_become_failure(self):
        bad = self._checker()
        bad["rows"][0]["trace_steps"] -= 1
        with self.assertRaises(card.CardError):
            card.build_card(bad)

    def test_terminal_parity_is_required(self):
        bad = self._checker()
        bad["rows"][1]["terminal_state_exact"] = False
        with self.assertRaises(card.CardError):
            card.build_card(bad)

    def test_mutation_changes_hash(self):
        out = card.build_card(self._checker())
        out["denominator"] = 99
        with self.assertRaises(card.CardError):
            card.validate_card(out)


if __name__ == "__main__":
    unittest.main()
