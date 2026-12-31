from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("candidate357", HERE / "build_candidate_card.py")
assert spec is not None and spec.loader is not None
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class CandidateCardTests(unittest.TestCase):
    def test_real_candidate_is_score_free_and_fail_closed(self):
        result = mod.build_candidate()
        self.assertFalse(result["admission"]["candidate_score_eligible"])
        self.assertFalse(result["admission"]["main_denominator_included"])
        self.assertEqual(result["admission"]["physical_trials"], 0)
        self.assertEqual(result["admission"]["model_scores"], 0)
        card = result["card"]
        self.assertEqual(card["ood"]["all"], {})
        self.assertEqual(card["ood"]["by_axis"], {})
        self.assertEqual(card["identity"]["official_aspire_score_claimed"], False)
        self.assertEqual(card["identity"]["main_denominator_included"], False)
        self.assertEqual(card["evidence"]["training_exposure_ledger"],
                         "absent; seen_status remains unknown")
        self.assertEqual(card["event_eligibility"]["terminal_hold"], [
            "robotwin2::fastwam::lift_pot::demo_clean::seed0"
        ])
        self.assertEqual(card["process_events"]["terminal_hold"], {
            "numerator": 1, "denominator": 1, "rate": 1.0
        })
        for event in ("route", "first_grasp", "transport", "release",
                      "drop", "regrasp", "recovery"):
            self.assertEqual(card["process_events"][event]["denominator"], 0)
            self.assertIsNone(card["process_events"][event]["rate"])
            self.assertEqual(card["event_eligibility"][event], [])
        self.assertEqual(result["source_audit"]["replay_actions_sha256"],
                         "a7602f07a1bf64a7d644acbfa16dca08023bddaf5f47eff14d902abd3668e38c")
        self.assertEqual(result["source_audit"]["replay_geometry_sha256"],
                         "0980fc82cde5dbed5fa2e2bd22ce4cb64251a3ea88104022ce6073c12687a7cf")
        self.assertEqual(result["source_audit"]["terminal_hold_first_physical_frame"], 8039)

    def test_event_extraction_never_invents_unobserved_events(self):
        evidence = mod.derive_event_evidence({"events": [
            {"kind": "physical_state", "physical_frame": 1, "phase": "policy"}
        ]})
        self.assertTrue(all(value is None for value in evidence.values()))

    def test_archive_hash_drift_is_rejected(self):
        original = mod.load_json

        def drifted(path):
            value = original(path)
            if path.name == "receipt.json":
                value = dict(value)
                value["actions_sha256"] = "0" * 64
            return value

        with patch.object(mod, "load_json", side_effect=drifted):
            with self.assertRaises(mod.AdmissionError):
                mod.audit_sources()

    def test_written_card_is_self_consistent(self):
        out = HERE / "_test_candidate_card.json"
        try:
            result = mod.write_candidate(out)
            loaded = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(loaded, result)
            card_module = mod.load_card_module()
            self.assertTrue(card_module.validate_card(loaded["card"]))
        finally:
            if out.exists():
                out.unlink()


if __name__ == "__main__":
    unittest.main()
