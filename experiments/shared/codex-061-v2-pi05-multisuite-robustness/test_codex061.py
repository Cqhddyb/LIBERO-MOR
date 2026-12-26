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


BUILD = load("codex061_build", HERE / "build_subset.py")
AGG = load("codex061_aggregate", HERE / "aggregate_multisuite.py")


class Codex061SubsetTests(unittest.TestCase):
    def test_four_suites_two_operators_and_fixed_denominator(self):
        entries = []
        for suite_index, suite in enumerate(BUILD.SUITES):
            for operator in BUILD.OPERATORS:
                entries.append({
                    "variant_id": f"{suite}-{operator}",
                    "suite": suite,
                    "task_id": 0,
                    "seed_index": 0,
                    "init_state_id": 100 + suite_index,
                    "severity_label": "easy",
                    "kind": operator,
                })
        manifest = {"entries": entries}
        subset = BUILD.build_subset(manifest, "manifest-sha")
        self.assertEqual(subset["selection"]["suites"], list(BUILD.SUITES))
        self.assertEqual(subset["selection"]["operators"], list(BUILD.OPERATORS))
        self.assertEqual(subset["selection"]["expected_perturbed_rows"], 8)
        self.assertEqual(subset["selection"]["expected_clean_rows"], 4)
        self.assertEqual(subset["selection"]["expected_rollouts"], 12)
        BUILD.validate_subset(subset, manifest, "manifest-sha")

    def test_sealed_task_is_rejected(self):
        entries = []
        for suite in BUILD.SUITES:
            for operator in BUILD.OPERATORS:
                entries.append({
                    "variant_id": f"{suite}-{operator}",
                    "suite": suite,
                    "task_id": 7 if suite == "libero_object" else 0,
                    "seed_index": 0,
                    "init_state_id": 1,
                    "severity_label": "easy",
                    "kind": operator,
                })
        with self.assertRaises(ValueError):
            BUILD.build_subset({"entries": entries}, "sha")


class Codex061AggregationTests(unittest.TestCase):
    def _rows(self, *, missing_states=False, with_nc=False):
        rows = []
        for suite in AGG.EXPECTED_SUITES:
            rows.append({
                "suite": suite,
                "task_id": 0,
                "seed_index": 0,
                "init_state_id": 100 + len(rows),
                "condition": "clean",
                "execution_valid": True,
                "success": True,
                **({} if missing_states else {"strict": True, "strict20": True, "relaxed": True, "weak": True}),
            })
            for operator in AGG.EXPECTED_OPERATORS:
                row = {
                    "suite": suite,
                    "task_id": 0,
                    "seed_index": 0,
                    "init_state_id": 100 + len(rows),
                    "condition": "perturbed",
                    "active_task_variant": {"kind": operator},
                    "execution_valid": True,
                    "success": True,
                }
                if not missing_states:
                    row.update({"strict": True, "strict20": True, "relaxed": True, "weak": True})
                rows.append(row)
        if with_nc:
            rows[-1]["success"] = "NC"
        return rows

    def _write_inputs(self, td: Path, rows, replay=None):
        results = td / "results.jsonl"
        results.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        subset = td / "subset.json"
        subset.write_text(json.dumps({
            "schema_version": "vla-diag-v2-paired-pilot-subset-v3",
            "selection": {"expected_rollouts": 12},
        }), encoding="utf-8")
        replay_path = None
        if replay is not None:
            replay_path = td / "replay.json"
            replay_path.write_text(json.dumps(replay), encoding="utf-8")
        return results, subset, replay_path

    def test_accepts_nested_variant_and_keeps_missing_states_not_recorded(self):
        with tempfile.TemporaryDirectory() as name:
            results, subset, replay = self._write_inputs(Path(name), self._rows(missing_states=True), {
                "mismatch_count": 0,
                "terminal_state_exact": True,
                "success_exact": True,
            })
            out = AGG.aggregate(results=results, subset=subset, replay=replay)
            self.assertEqual(out["status"], "admitted")
            self.assertEqual(out["rows"], 12)
            self.assertEqual(out["strict_state_counts"], {"not_recorded": 12})
            self.assertEqual(out["weak_state_counts"], {"not_recorded": 12})

    def test_nc_is_not_counted_as_zero(self):
        with tempfile.TemporaryDirectory() as name:
            results, subset, replay = self._write_inputs(Path(name), self._rows(with_nc=True), None)
            out = AGG.aggregate(results=results, subset=subset)
            self.assertEqual(out["success"]["denominator"], 11)
            self.assertEqual(out["success"]["successes"], 11)
            self.assertEqual(out["by_condition"]["perturbed"], {"nc": 1, "true": 7})

    def test_replay_failure_rejects_admission(self):
        with tempfile.TemporaryDirectory() as name:
            results, subset, replay = self._write_inputs(Path(name), self._rows(), {
                "mismatch_count": 1,
                "terminal_state_exact": False,
                "success_exact": True,
            })
            with self.assertRaises(ValueError):
                AGG.aggregate(results=results, subset=subset, replay=replay)


if __name__ == "__main__":
    unittest.main()
