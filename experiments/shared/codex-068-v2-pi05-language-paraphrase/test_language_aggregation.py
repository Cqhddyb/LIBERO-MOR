from pathlib import Path
import json
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aggregate_language_paraphrase as a


class LanguageAggregationTest(unittest.TestCase):
    def _subset(self):
        return {
            "schema_version": "vla-diag-v2-full-process-paired-subset-v1",
            "experiment": a.EXPERIMENT,
            "selection": {
                "operator": "paraphrase",
                "family": "language",
                "expected_perturbed_rows": 12,
                "expected_clean_rows": 12,
                "expected_rollouts": 24,
                "paired_clean": True,
                "preserve_source_episode_ids": True,
            },
            "variant_ids": [f"v{i}" for i in range(12)],
        }

    def _rows(self):
        rows = []
        for i in range(12):
            common = {"suite": a.EXPECTED_SUITES[i % 4], "task_id": i // 4,
                      "seed_index": 0, "init_state_id": i,
                      "execution_valid": True, "success": True,
                      "variant_id": f"v{i}", "paired_variant_id": f"v{i}"}
            rows.append({**common, "condition": "clean"})
            rows.append({**common, "condition": "perturbed", "kind": "paraphrase"})
        return rows

    def _replay(self):
        return {"mismatch_count": 0, "terminal_state_exact": True,
                "success_exact": True, "physical_trials": 0, "model_scores": 0}

    def test_admits_exact_replay_and_preserves_score_boundary(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            result = root / "results.jsonl"
            result.write_text("".join(json.dumps(row) + "\n" for row in self._rows()), encoding="utf-8")
            subset = root / "subset.json"
            subset.write_text(json.dumps(self._subset()), encoding="utf-8")
            replay = root / "replay.json"
            replay.write_text(json.dumps(self._replay()), encoding="utf-8")
            out = a.aggregate(results=result, subset=subset, replay=replay)
        self.assertEqual(out["status"], "admitted_evidence_only")
        self.assertEqual(out["execution_valid"], {"valid": 24, "total": 24})
        self.assertEqual(out["strict"], "not_recorded")
        self.assertEqual(out["score_boundary"]["model_scores"], 0)

    def test_rejects_missing_pair_and_nonzero_replay(self):
        rows = self._rows()
        rows.pop()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            result = root / "results.jsonl"
            result.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
            subset = root / "subset.json"
            subset.write_text(json.dumps(self._subset()), encoding="utf-8")
            replay = root / "replay.json"
            replay.write_text(json.dumps({**self._replay(), "mismatch_count": 1}), encoding="utf-8")
            with self.assertRaises(a.AggregationError):
                a.aggregate(results=result, subset=subset, replay=replay)


if __name__ == "__main__":
    unittest.main()
