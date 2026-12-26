from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

HERE = Path(__file__).resolve().parent

def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

BUILD = load("codex063_build", HERE / "build_subset.py")
AGG = load("codex063_aggregate", HERE / "aggregate_full_process.py")

class SubsetTests(unittest.TestCase):
    def test_five_families_and_24_rows_are_frozen(self):
        entries = []
        for suite_index, suite in enumerate(BUILD.SUITES):
            for operator in BUILD.OPERATORS:
                entries.append({
                    "variant_id": f"{suite}-{operator}",
                    "suite": suite,
                    "task_id": 0,
                    "seed_index": 0,
                    "init_state_id": 200 + suite_index,
                    "severity_label": "easy",
                    "kind": operator,
                })
        subset = BUILD.build_subset({"entries": entries}, "sha")
        self.assertEqual(subset["selection"]["expected_perturbed_rows"], 20)
        self.assertEqual(subset["selection"]["expected_clean_rows"], 4)
        self.assertEqual(subset["selection"]["expected_rollouts"], 24)
        self.assertEqual(set(subset["selection"]["families"].values()), {
            "visual", "language", "proprioception", "action_execution", "environment"
        })
        BUILD.validate_subset(subset, {"entries": entries}, "sha")

    def test_sealed_task_rejected(self):
        entries = []
        for suite in BUILD.SUITES:
            for operator in BUILD.OPERATORS:
                entries.append({
                    "variant_id": f"{suite}-{operator}", "suite": suite,
                    "task_id": 7 if suite == "libero_object" else 0,
                    "seed_index": 0, "init_state_id": 1,
                    "severity_label": "easy", "kind": operator,
                })
        with self.assertRaises(ValueError):
            BUILD.build_subset({"entries": entries}, "sha")

class AggregateTests(unittest.TestCase):
    def _rows(self, missing_states=False, nc=False):
        rows = []
        for suite in AGG.EXPECTED_SUITES:
            base = {
                "suite": suite, "task_id": 0, "seed_index": 0,
                "init_state_id": 300 + len(rows), "condition": "clean",
                "paired_variant_id": f"{suite}-motion_blur",
                "execution_valid": True, "success": True,
            }
            if not missing_states:
                base.update({"strict": True, "strict20": True, "relaxed": True, "weak": True})
            rows.append(base)
            for operator in AGG.EXPECTED_OPERATORS:
                row = {
                    "suite": suite, "task_id": 0, "seed_index": 0,
                    "init_state_id": 300 + len(rows), "condition": "perturbed",
                    "active_task_variant": {"kind": operator},
                    "paired_variant_id": f"{suite}-{operator}",
                    "execution_valid": True, "success": True,
                }
                if not missing_states:
                    row.update({"strict": True, "strict20": True, "relaxed": True, "weak": True})
                rows.append(row)
        if nc:
            rows[-1]["success"] = "NC"
        return rows

    def _inputs(self, td: Path, rows, replay=None):
        results = td / "results.jsonl"
        results.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        subset = td / "subset.json"
        subset.write_text(json.dumps({
            "schema_version": "vla-diag-v2-full-process-paired-subset-v1",
            "selection": {"expected_rollouts": 24, "operators": list(AGG.EXPECTED_OPERATORS)},
            "variant_ids": [row["paired_variant_id"] for row in rows if row["condition"] == "perturbed"],
        }), encoding="utf-8")
        replay_path = None
        if replay is not None:
            replay_path = td / "replay.json"
            replay_path.write_text(json.dumps(replay), encoding="utf-8")
        return results, subset, replay_path

    def test_family_aggregation_and_missing_states(self):
        with tempfile.TemporaryDirectory() as name:
            results, subset, replay = self._inputs(Path(name), self._rows(missing_states=True), {
                "mismatch_count": 0, "terminal_state_exact": True, "success_exact": True,
            })
            value = AGG.aggregate(results=results, subset=subset, replay=replay)
            self.assertEqual(value["status"], "admitted")
            self.assertEqual(value["rows"], 24)
            self.assertEqual(value["by_family"]["visual"]["operator"], "motion_blur")
            self.assertEqual(value["strict_state_counts"], {"not_recorded": 24})

    def test_nc_is_not_zero(self):
        with tempfile.TemporaryDirectory() as name:
            results, subset, _ = self._inputs(Path(name), self._rows(nc=True))
            value = AGG.aggregate(results=results, subset=subset)
            self.assertEqual(value["success"]["denominator"], 23)
            self.assertEqual(value["by_condition"]["perturbed"]["nc"], 1)

    def test_bad_replay_rejected(self):
        with tempfile.TemporaryDirectory() as name:
            results, subset, replay = self._inputs(Path(name), self._rows(), {
                "mismatch_count": 1, "terminal_state_exact": False, "success_exact": True,
            })
            with self.assertRaises(ValueError):
                AGG.aggregate(results=results, subset=subset, replay=replay)

if __name__ == "__main__":
    unittest.main()
