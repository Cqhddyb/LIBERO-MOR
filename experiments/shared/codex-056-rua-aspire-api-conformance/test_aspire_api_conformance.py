from pathlib import Path
import json
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aspire_api_conformance as c


class AspireApiConformanceTest(unittest.TestCase):
    def test_public_api_shape_smoke_is_score_free(self):
        result = c.self_test()
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["normalized_events"], [
            "read", "action", "request.status", "policy.record", "done",
        ])
        self.assertEqual(result["policy_usage_calls"], 1)
        self.assertEqual(result["physical_trials"], 0)
        self.assertEqual(result["model_scores"], 0)
        self.assertFalse(result["official_score_imported"])

    def test_contract_names_the_mature_surface(self):
        contract = c.contract()
        self.assertIn("id", contract["required_surface"]["response"])
        self.assertIn("request.status", contract["required_surface"]["api"])
        self.assertIn("model.request.attempt", contract["required_surface"]["api"])
        self.assertFalse(contract["score_boundary"]["official_score_imported"])


if __name__ == "__main__":
    unittest.main()
