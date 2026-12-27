import json
import tempfile
import unittest
from pathlib import Path

import aspire_diagnostic_card as card


class AspireDiagnosticCardTests(unittest.TestCase):
    def _receipt(self, *, protocol="transfer", phase="exam", condition=True, status="ready_for_vla_diag_scoring"):
        receipt = {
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
        }
        receipt["receipt_sha256"] = card.digest(receipt)
        return receipt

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

    def test_public_aspire_run_tree_supplies_process_and_timing_observations(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "run"
            (root / "trace" / "calls" / "call-000001-api_action").mkdir(parents=True)
            (root / "trace" / "model").mkdir(parents=True)
            (root / "episode").mkdir(parents=True)
            (root / "evaluation").mkdir(parents=True)
            (root / "source").mkdir(parents=True)
            (root / "trace" / "events.jsonl").write_text(
                json.dumps({"event": "span_start", "name": "api.action", "category": "action"})
                + "\n"
                + json.dumps({"event": "span_end", "name": "api.action", "category": "action"})
                + "\n",
                encoding="utf-8",
            )
            (root / "episode" / "steps.jsonl").write_text(
                json.dumps({"step_index": 1, "simulator_time_s": 0.05}) + "\n", encoding="utf-8"
            )
            (root / "trace" / "model" / "turns.jsonl").write_text(
                json.dumps({"role": "assistant", "request_id": "r0"}) + "\n", encoding="utf-8"
            )
            (root / "run.json").write_text(json.dumps({"status": "finalized"}), encoding="utf-8")
            (root / "outcome.json").write_text(
                json.dumps({
                    "program_ok": True,
                    "task_success": True,
                    "protocol_success": True,
                    "steps_executed": 1,
                    "simulator_duration_s": 0.05,
                    "wall_duration_s": 1.5,
                    "termination_reason": "task_succeeded",
                    "timing": {"wall_s": 1.5, "buckets": {"adapter_step": {"seconds": 0.2}}},
                }),
                encoding="utf-8",
            )
            out = card.build_card(self._receipt(), run_root=root)
            card.validate_card(out)
            obs = out["process_observations"]
            self.assertEqual(obs["trace_span_count"], 1)
            self.assertEqual(obs["episode_steps_observed"], 1)
            self.assertEqual(obs["model_turns_observed"], 1)
            self.assertEqual(obs["wall_clock_ms"], 1500)
            self.assertEqual(obs["sim_clock_ms"], 50)
            self.assertEqual(obs["termination_reason"], "task_succeeded")
            self.assertEqual(obs["steps_executed"], 1)
            self.assertTrue(out["source_receipt"]["run_root_attached"])
            self.assertIsNone(out["scores"]["strict"])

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

    def test_transfer_is_not_itself_an_exam_and_skill_text_is_not_reuse(self):
        for phase, level in (("playground", "playground"), (None, "unknown")):
            out = card.build_card(self._receipt(phase=phase), [{"event": "frozen_manifest", "skill_id": "pick"}])
            self.assertEqual(out["identity"]["exposure_level"], level)
            self.assertFalse(out["evidence_gates"]["candidate_score_eligible"])
            self.assertEqual(out["process_observations"]["declared_reused_skill_ids"], [])
            self.assertIsNone(out["process_observations"]["frozen_skill_execution_verified"])
        bad = self._receipt()
        bad["run_identity"]["seed"] = 1
        with self.assertRaises(card.CardError):
            card.build_card(bad)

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
