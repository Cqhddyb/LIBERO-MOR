from __future__ import annotations

import json
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

analysis_spec = importlib.util.spec_from_file_location(
    "test_paired_analysis_runtime",
    ROOT / "libero" / "libero" / "benchmark" / "paired_analysis.py",
)
if analysis_spec is None or analysis_spec.loader is None:
    raise ImportError("could not load paired_analysis.py")
analysis_api = importlib.util.module_from_spec(analysis_spec)
sys.modules[analysis_spec.name] = analysis_api
analysis_spec.loader.exec_module(analysis_api)
analyze_pairs = analysis_api.analyze_pairs
load_jsonl = analysis_api.load_jsonl
pair_records = analysis_api.pair_records
write_analysis = analysis_api.write_analysis


def row(
    variant: str,
    condition: str,
    success: bool,
    *,
    policy: str = "policy-a",
    suite: str = "libero_spatial",
    modality: str = "vision",
    severity: str = "easy",
    severity_level: int = 1,
    task_id: int = 0,
    init_state_id: int = 0,
) -> dict:
    return {
        "variant_id": variant if condition == "perturbed" else f"clean:{variant}",
        "paired_variant_id": variant,
        "policy_name": policy,
        "condition": condition,
        "success": success,
        "episode_length": 10,
        "runtime": 0.5,
        "execution_valid": True,
        "error": None,
        "suite": suite,
        "task_id": task_id,
        "seed_index": 0,
        "init_state_id": init_state_id,
        "pairing_key": {
            "suite": suite,
            "task_id": task_id,
            "seed_index": 0,
            "init_state_id": init_state_id,
        },
        "perturbation": None if condition == "clean" else {
            "type": "gaussian_noise",
            "modality": modality,
            "severity": severity,
            "severity_level": severity_level,
        },
    }


class PairedMetricTest(unittest.TestCase):
    def load(self, rows: list[dict], condition: str):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "rows.jsonl"
            path.write_text("".join(json.dumps(item) + "\n" for item in rows))
            return load_jsonl(path, expected_condition=condition)

    def test_metric_values_and_transitions(self) -> None:
        outcomes = ((True, True), (True, False), (False, True), (False, False))
        clean_rows = []
        perturbed_rows = []
        for index, (clean_success, perturbed_success) in enumerate(outcomes):
            variant = f"variant-{index}"
            clean_rows.append(row(variant, "clean", clean_success, init_state_id=index))
            perturbed_rows.append(row(variant, "perturbed", perturbed_success, init_state_id=index))
        pairs = pair_records(self.load(clean_rows, "clean"), self.load(perturbed_rows, "perturbed"))
        summary = analyze_pairs(pairs)
        overall = summary["tables"]["overall"][0]
        self.assertEqual(overall["pairs"], 4)
        self.assertEqual(overall["clean_success_rate"], 0.5)
        self.assertEqual(overall["perturbed_success_rate"], 0.5)
        self.assertEqual(overall["delta_sr"], 0.0)
        self.assertEqual(overall["relative_robustness"], 1.0)
        self.assertEqual(overall["both_success"], 1)
        self.assertEqual(overall["clean_only_success"], 1)
        self.assertEqual(overall["perturbed_only_success"], 1)
        self.assertEqual(overall["neither_success"], 1)

    def test_relative_robustness_is_null_for_zero_clean_baseline(self) -> None:
        clean = self.load([row("v", "clean", False)], "clean")
        perturbed = self.load([row("v", "perturbed", False)], "perturbed")
        overall = analyze_pairs(pair_records(clean, perturbed))["tables"]["overall"][0]
        self.assertIsNone(overall["relative_robustness"])

    def test_nonzero_degradation_formula(self) -> None:
        clean_rows = []
        perturbed_rows = []
        for index, (clean_success, perturbed_success) in enumerate(
            ((True, True), (True, False), (True, False), (False, False))
        ):
            variant = f"degradation-{index}"
            clean_rows.append(row(variant, "clean", clean_success, init_state_id=index))
            perturbed_rows.append(row(variant, "perturbed", perturbed_success, init_state_id=index))
        overall = analyze_pairs(pair_records(
            self.load(clean_rows, "clean"), self.load(perturbed_rows, "perturbed")
        ))["tables"]["overall"][0]
        self.assertEqual(overall["clean_success_rate"], 0.75)
        self.assertEqual(overall["perturbed_success_rate"], 0.25)
        self.assertEqual(overall["delta_sr"], -0.5)
        self.assertEqual(overall["absolute_drop"], 0.5)
        self.assertAlmostEqual(overall["relative_robustness"], 1.0 / 3.0)

    def test_groups_use_perturbed_metadata(self) -> None:
        clean_rows = [row("v1", "clean", True), row("v2", "clean", True, suite="libero_goal")]
        perturbed_rows = [
            row("v1", "perturbed", False, modality="vision", severity="easy"),
            row("v2", "perturbed", True, suite="libero_goal", modality="language", severity="hard"),
        ]
        summary = analyze_pairs(pair_records(self.load(clean_rows, "clean"), self.load(perturbed_rows, "perturbed")))
        self.assertEqual({item["group"] for item in summary["tables"]["by_modality"]}, {"vision", "language"})
        self.assertEqual({item["group"] for item in summary["tables"]["by_severity"]}, {"easy", "hard"})
        self.assertEqual({item["group"] for item in summary["tables"]["by_suite"]}, {"libero_spatial", "libero_goal"})

    def test_unpaired_and_invalid_records_fail_loudly(self) -> None:
        clean = self.load([row("clean-v", "clean", True)], "clean")
        perturbed = self.load([row("other-v", "perturbed", False, init_state_id=2)], "perturbed")
        with self.assertRaisesRegex(ValueError, "no unambiguous clean pair"):
            pair_records(clean, perturbed)
        invalid = row("v", "clean", False)
        invalid["execution_valid"] = False
        with self.assertRaisesRegex(ValueError, "execution_valid is false"):
            self.load([invalid], "clean")

    def test_same_mixed_jsonl_can_feed_both_inputs(self) -> None:
        rows = [row("v", "clean", True), row("v", "perturbed", False)]
        clean = self.load(rows, "clean")
        perturbed = self.load(rows, "perturbed")
        self.assertEqual(len(pair_records(clean, perturbed)), 1)

    def test_common_clean_baseline_can_pair_by_four_field_key(self) -> None:
        clean_row = row("clean-baseline", "clean", True)
        perturbed_rows = [
            row("variant-a", "perturbed", False),
            row("variant-b", "perturbed", True),
        ]
        pairs = pair_records(
            self.load([clean_row], "clean"),
            self.load(perturbed_rows, "perturbed"),
        )
        self.assertEqual(len(pairs), 2)
        self.assertTrue(all(pair.clean.paired_variant_id == "clean-baseline" for pair in pairs))

    def test_writes_all_tables_and_null_csv_cell(self) -> None:
        pairs = pair_records(
            self.load([row("v", "clean", False)], "clean"),
            self.load([row("v", "perturbed", False)], "perturbed"),
        )
        summary = analyze_pairs(pairs)
        with tempfile.TemporaryDirectory() as directory:
            outputs = write_analysis(directory, pairs, summary)
            self.assertEqual(
                set(outputs),
                {
                    "overall", "by_modality", "by_severity", "by_suite",
                    "by_perturbation", "severity_curves",
                    "severity_monotonicity", "perturbation_effectiveness",
                    "paired_episodes", "summary",
                },
            )
            overall = Path(outputs["overall"]).read_text()
            self.assertIn("relative_robustness", overall)
            self.assertIn(",0,0,", overall)
            parsed = json.loads(Path(outputs["summary"]).read_text())
            self.assertIsNone(parsed["tables"]["overall"][0]["relative_robustness"])

    def test_monotonicity_and_effectiveness_diagnostics(self) -> None:
        clean_rows = []
        perturbed_rows = []
        # Perturbed SR is 1.0, 0.5, 0.0, so this is monotonic and effective.
        outcomes = {
            "easy": (True, True),
            "medium": (True, False),
            "hard": (False, False),
        }
        for severity_index, (severity, pair_outcomes) in enumerate(outcomes.items(), start=1):
            for replicate in range(2):
                variant = f"diagnostic-{severity}-{replicate}"
                clean_success, perturbed_success = pair_outcomes
                clean_rows.append(row(
                    variant, "clean", clean_success,
                    severity=severity, severity_level=severity_index,
                    init_state_id=severity_index * 10 + replicate,
                ))
                perturbed_rows.append(row(
                    variant, "perturbed", perturbed_success,
                    severity=severity, severity_level=severity_index,
                    init_state_id=severity_index * 10 + replicate,
                ))
        summary = analyze_pairs(pair_records(
            self.load(clean_rows, "clean"), self.load(perturbed_rows, "perturbed")
        ))
        monotonic = summary["tables"]["severity_monotonicity"][0]
        effective = summary["tables"]["perturbation_effectiveness"][0]
        curve = summary["tables"]["severity_curves"]
        self.assertEqual(monotonic["status"], "pass")
        self.assertEqual(monotonic["easy_success_rate"], 1.0)
        self.assertEqual(monotonic["medium_success_rate"], 0.0)
        self.assertEqual(monotonic["trend_direction"], "decreasing")
        self.assertLess(monotonic["trend_p_value_one_sided_decreasing"], 0.05)
        self.assertEqual(len(curve), 3)
        self.assertLess(curve[0]["perturbed_success_rate_ci_low"], 1.0)
        self.assertGreaterEqual(curve[0]["delta_sr_ci_high"], curve[0]["delta_sr_ci_low"])
        self.assertEqual(summary["tables"]["by_perturbation"][0]["group"], "gaussian_noise")
        self.assertTrue(effective["effective"])
        self.assertGreater(effective["absolute_drop"], 0)


if __name__ == "__main__":
    unittest.main()
