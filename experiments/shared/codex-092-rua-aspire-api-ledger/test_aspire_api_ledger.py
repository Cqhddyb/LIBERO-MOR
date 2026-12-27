import json
import tempfile
import unittest
from pathlib import Path

import aspire_api_ledger as ledger


class AspireApiLedgerTests(unittest.TestCase):
    def _receipt(self):
        return {
            "protocol": ledger.NORMALIZER_PROTOCOL,
            "run_identity": {
                "protocol": "transfer",
                "phase": "exam",
                "scene": "supermarket",
                "target": "B1",
                "seed": 0,
            },
            "receipt_sha256": "receipt-sha",
            "score_boundary": {
                "official_score_imported": False,
                "vla_diag_score_emitted": False,
                "native_vla_leaderboard": False,
            },
            "physical_trials": 0,
            "model_scores": 0,
            "sealed_holdout_touched": False,
        }

    def test_explicit_api_methods_are_counted_without_promoting_generic_events(self):
        run = {
            "root": "/tmp/run",
            "events": [
                {"name": "api.model.open"},
                {"method": "api.model.coding"},
                {"name": "api.action", "category": "action"},
                {"kind": "verification"},
                {"kind": "recovery_retry", "failure_stage": "execution"},
            ],
            "calls": [],
            "model_turns": [{"request_id": "r0"}],
            "steps": [{"step_index": 1}],
        }
        out = ledger.build_ledger(self._receipt(), run)
        ledger.validate_ledger(out)
        primary = out["api_method_ledger"]["primary"]
        self.assertEqual(primary["source"], "trace_events")
        self.assertEqual(primary["counts"]["api.model.open"], 1)
        self.assertEqual(primary["counts"]["api.model.coding"], 1)
        self.assertEqual(primary["counts"]["api.action"], 1)
        self.assertNotIn("api.verification", primary["counts"])
        self.assertEqual(out["process_signals"]["verification_records"], 1)
        self.assertEqual(out["process_signals"]["recovery_signals"], 1)
        self.assertEqual(out["scores"]["status"], "not_emitted")

    def test_call_spans_are_primary_and_event_counts_remain_separate(self):
        run = {
            "root": "/tmp/run",
            "events": [{"name": "api.action"}, {"name": "api.model.open"}],
            "calls": [
                {"name": "call-000001-api_action"},
                {"name": "call-000002-api_model_open"},
            ],
            "model_turns": [],
            "steps": [],
        }
        out = ledger.build_ledger(self._receipt(), run)
        primary = out["api_method_ledger"]["primary"]
        self.assertEqual(primary["source"], "trace_call_spans")
        self.assertEqual(primary["counts"]["api.action"], 1)
        self.assertEqual(primary["counts"]["api.model.open"], 1)
        self.assertEqual(out["api_method_ledger"]["from_trace_events"]["api.action"], 1)
        self.assertTrue(out["api_method_ledger"]["method_sources_are_separate"])

    def test_usage_is_evidence_only_and_not_added_to_trace_counts(self):
        run = {
            "root": "/tmp/run",
            "events": [{"name": "api.model.open"}],
            "calls": [],
            "model_turns": [],
            "steps": [],
            "model_usage": {
                "by_source": {
                    "gateway": {"requests": 4, "method": "api.model.open"},
                    "policy": {"requests": 2, "method": "api.model.request"},
                }
            },
        }
        out = ledger.build_ledger(self._receipt(), run)
        self.assertEqual(out["api_method_ledger"]["from_trace_events"]["api.model.open"], 1)
        self.assertEqual(out["api_method_ledger"]["from_model_usage"]["api.model.open"], 1)
        self.assertEqual(out["model_usage_evidence"]["sources"], ["gateway", "policy"])
        self.assertEqual(out["model_scores"], 0)

    def test_receipt_only_is_explicitly_unobserved(self):
        out = ledger.build_ledger(self._receipt())
        ledger.validate_ledger(out)
        self.assertFalse(out["trace_coverage"]["trace_present"])
        self.assertEqual(out["api_method_ledger"]["primary"]["source"], "unobserved")
        self.assertEqual(out["api_method_ledger"]["primary"]["counts"], {})

    def test_run_tree_loader_reads_public_artifact_shape(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "run"
            (root / "trace" / "events.jsonl").parent.mkdir(parents=True)
            (root / "trace" / "calls" / "call-000001-api_action").mkdir(parents=True)
            (root / "trace" / "model").mkdir(parents=True)
            (root / "episode").mkdir(parents=True)
            (root / "trace" / "events.jsonl").write_text(json.dumps({"name": "api.action"}) + "\n", encoding="utf-8")
            (root / "trace" / "calls" / "call-000001-api_action" / "input.json").write_text(
                json.dumps({"method": "api.action"}), encoding="utf-8"
            )
            (root / "trace" / "model" / "turns.jsonl").write_text(json.dumps({"request_id": "r0"}) + "\n", encoding="utf-8")
            (root / "episode" / "steps.jsonl").write_text(json.dumps({"step_index": 0}) + "\n", encoding="utf-8")
            loaded = ledger._load_run_tree(root)
            out = ledger.build_ledger(self._receipt(), loaded)
            self.assertEqual(out["trace_coverage"]["events_observed"], 1)
            self.assertEqual(out["trace_coverage"]["call_spans_observed"], 1)
            self.assertEqual(out["api_method_ledger"]["primary"]["source"], "trace_call_spans")

    def test_score_and_sealed_boundaries_fail_closed(self):
        bad = self._receipt()
        bad["model_scores"] = 1
        with self.assertRaises(ledger.LedgerError):
            ledger.build_ledger(bad)
        bad = self._receipt()
        bad["sealed_holdout_touched"] = True
        with self.assertRaises(ledger.LedgerError):
            ledger.build_ledger(bad)


if __name__ == "__main__":
    unittest.main()
