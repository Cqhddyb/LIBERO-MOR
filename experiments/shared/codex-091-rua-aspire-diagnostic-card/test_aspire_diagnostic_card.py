import json
import tempfile
import unittest
from pathlib import Path

import aspire_diagnostic_card as card


class AspireDiagnosticCardTests(unittest.TestCase):
    def _receipt(self, *, protocol="transfer", phase="exam", condition=True, status="ready_for_vla_diag_scoring"):
        return {
            "protocol": "vla-diag-rua-roborsibench-aspire-run-evidence-normalizer-v1",
            "experiment": "codex-090-rua-aspire-run-evidence-normalizer",
            "run_identity": {
                "protocol": protocol,
                "phase": phase,
                "scene": "supermarket",
                "target": "B1",
                "seed": 0,
            },
            "status": status,
            "condition": ({
                "condition_id": "vision_occlusion",
                "paired_clean_id": "clean-seed-0",
                "seed": 0,
                "hidden_from_policy": True,
            } if condition else {}),
            "official_evidence": {
                "official_declarations": {
                    "official_success_declared": True,
                    "official_score_present": True,
                },
                "model_usage": {"gateway": {"requests": 2}, "policy": {"requests": 3}},
            },
            "independent_gates": {
                "physical_checker": {"passed": True},
                "cpu_no_render_replay": {"passed": True},
                "candidate_score_eligible": True,
            },
            "score_boundary": dict(card.SCORE_BOUNDARY),
            "physical_trials": 0,
            "model_scores": 0,
            "sealed_holdout_touched": False,
            "receipt_sha256": "receipt-sha",
        }

    def test_process_observations_and_exposure_are_standardized_without_scores(self):
        receipt = self._receipt()
        trace = {
            "events": [
                {"kind": "program_attempt", "attempt_id": "a0"},
                {"kind": "tool_call", "tool": "plan_motion"},
                {"kind": "action_execute"},
                {"kind": "verification", "stage": "release"},
                {"kind": "recovery_retry", "failure_stage": "execution"},
                {"kind": "skill_reuse", "skill_id": "pick"},
            ],
            "wall_clock_ms": 1234,
            "sim_clock_ms": 900,
            "policy_wait_ms": 250,
        }
        out = card.build_card(receipt, trace)
        card.validate_card(out)
        self.assertEqual(out["identity"]["exposure_level"], "transfer_exam")
        self.assertEqual(out["process_observations"]["trace_event_count"], 6)
        self.assertEqual(out["process_observations"]["program_attempts_observed"], 1)
        self.assertGreaterEqual(out["process_observations"]["recovery_events_observed"], 1)
        self.assertEqual(out["process_observations"]["wall_clock_ms"], 1234)
        self.assertIsNone(out["scores"]["strict"])
        self.assertFalse(out["score_boundary"]["official_score_imported"])

    def test_official_success_never_becomes_strict(self):
        out = card.build_card(self._receipt(), {"events": [{"kind": "done", "success": True}]})
        self.assertTrue(out["official_evidence"]["official_success_declared"])
        self.assertIsNone(out["scores"]["strict"])
        self.assertEqual(out["scores"]["status"], "not_emitted")
        self.assertEqual(out["physical_trials"], 0)
        self.assertEqual(out["model_scores"], 0)

    def test_playground_is_exposure_only(self):
        out = card.build_card(self._receipt(protocol="direct", phase="playground"))
        self.assertEqual(out["identity"]["exposure_level"], "playground")
        self.assertFalse(out["evidence_gates"]["candidate_score_eligible"])
        self.assertTrue(any("Playground" in item for item in out["errors"]))

    def test_missing_trace_and_condition_are_explicit(self):
        out = card.build_card(self._receipt(condition=False), None)
        card.validate_card(out)
        self.assertFalse(out["process_observations"]["trace_present"])
        self.assertFalse(out["condition"]["receipt_present"])
        self.assertTrue(any("trace" in item for item in out["errors"]))
        self.assertTrue(any("condition" in item for item in out["errors"]))

    def test_mutation_is_detected(self):
        out = card.build_card(self._receipt(), [])
        out["identity"]["target"] = "C1"
        with self.assertRaises(card.CardError):
            card.validate_card(out)

    def test_sealed_holdout_is_rejected(self):
        receipt = self._receipt()
        receipt["sealed_holdout_touched"] = True
        with self.assertRaises(card.CardError):
            card.build_card(receipt)


if __name__ == "__main__":
    unittest.main()
