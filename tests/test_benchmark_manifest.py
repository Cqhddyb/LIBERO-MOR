from __future__ import annotations

import importlib.util
import json
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "libero" / "libero" / "benchmark" / "multimodal_manifest.py"
SPEC = importlib.util.spec_from_file_location("test_multimodal_manifest_module", SOURCE)
if SPEC is None or SPEC.loader is None:
    raise ImportError(SOURCE)
generator = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = generator
SPEC.loader.exec_module(generator)
LIBERO_ROOT = ROOT / "libero" / "libero"


class TaskSuiteLoaderTest(unittest.TestCase):
    def test_all_four_original_suites(self) -> None:
        loader = generator.TaskSuiteLoader(LIBERO_ROOT)
        all_tasks = []
        for suite in generator.SUPPORTED_SUITES:
            tasks = loader.load(suite)
            self.assertEqual(len(tasks), 10)
            self.assertEqual([task.task_id for task in tasks], list(range(10)))
            self.assertTrue(all(task.suite == suite for task in tasks))
            self.assertTrue(all(task.language_instruction for task in tasks))
            all_tasks.extend(tasks)
        self.assertEqual(len(all_tasks), 40)

    def test_filtered_loader_skips_sealed_task_files(self) -> None:
        loader = generator.TaskSuiteLoader(LIBERO_ROOT)
        tasks = loader.load_filtered("libero_object", exclude_task_ids=(7, 8, 9))
        self.assertEqual([task.task_id for task in tasks], list(range(7)))


class BenchmarkManifestTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.full_config = generator.load_benchmark_config(ROOT / "configs" / "benchmark" / "full.yaml")
        cls.full_manifest = generator.build_benchmark_manifest(cls.full_config, LIBERO_ROOT)

    def test_full_scale_and_coverage(self) -> None:
        manifest = self.full_manifest
        stats = manifest["statistics"]
        self.assertEqual(stats["total_tasks"], 40)
        self.assertEqual(stats["total_variants"], 13_200)
        self.assertEqual(set(stats["by_suite"].values()), {3_300})
        self.assertEqual(stats["by_modality"], {
            "action": 1_800,
            "environment": 1_200,
            "language": 2_400,
            "proprioception": 1_800,
            "vision": 6_000,
        })
        self.assertEqual(set(stats["by_perturbation"].values()), {600})
        self.assertEqual(stats["by_severity"], {"easy": 4_400, "hard": 4_400, "medium": 4_400})
        self.assertEqual(set(stats["by_seed_index"].values()), {2_640})

    def test_repeated_build_is_byte_identical(self) -> None:
        repeated = generator.build_benchmark_manifest(self.full_config, LIBERO_ROOT)
        self.assertEqual(generator.manifest_json(self.full_manifest), generator.manifest_json(repeated))

    def test_checked_in_full_manifest_is_current(self) -> None:
        self.assertEqual(
            (ROOT / "benchmark_manifest.json").read_text(encoding="utf-8"),
            generator.manifest_json(self.full_manifest),
        )

    def test_ids_conditions_and_parameters_are_unique_and_fixed(self) -> None:
        entries = self.full_manifest["entries"]
        self.assertEqual(len({row["variant_id"] for row in entries}), len(entries))
        self.assertEqual(len({
            (
                row["suite"], row["task_id"], row["kind"],
                row["severity_label"], row["seed_index"],
            )
            for row in entries
        }), len(entries))
        for row in entries:
            self.assertEqual(
                row["parameters"],
                generator.SEVERITY_PARAMETERS[row["kind"]][row["severity_label"]],
            )

    def test_init_states_are_paired_across_conditions(self) -> None:
        paired = {}
        for row in self.full_manifest["entries"]:
            key = (row["suite"], row["task_id"], row["seed_index"])
            paired.setdefault(key, set()).add(row["init_state_id"])
        self.assertTrue(paired)
        self.assertTrue(all(len(ids) == 1 for ids in paired.values()))
        for suite in generator.SUPPORTED_SUITES:
            for task_id in range(10):
                ids = [next(iter(paired[(suite, task_id, seed)])) for seed in range(5)]
                self.assertEqual(len(ids), len(set(ids)))

    def test_manifest_contains_no_rollout_payload(self) -> None:
        self.assertFalse(self.full_manifest["benchmark"]["contains_rollouts"])
        serialized = generator.manifest_json(self.full_manifest).lower()
        for forbidden in ("observations", "actions", "trajectory", "success_rate"):
            self.assertNotIn(f'"{forbidden}"', serialized)

    def test_small_preset_meets_smoke_test_requirements(self) -> None:
        config = generator.load_benchmark_config(ROOT / "configs" / "benchmark" / "small.yaml")
        first = generator.build_benchmark_manifest(config, LIBERO_ROOT)
        second = generator.build_benchmark_manifest(config, LIBERO_ROOT)
        self.assertEqual(first["statistics"]["total_tasks"], 8)
        self.assertEqual(first["statistics"]["total_variants"], 240)
        self.assertEqual(set(first["statistics"]["by_suite"].values()), {60})
        self.assertEqual(set(first["statistics"]["by_modality"]), set(generator.MODALITY_PERTURBATIONS))
        self.assertEqual(
            [row["variant_id"] for row in first["entries"]],
            [row["variant_id"] for row in second["entries"]],
        )

    def test_json_round_trip_validates(self) -> None:
        round_trip = json.loads(generator.manifest_json(self.full_manifest))
        generator.validate_manifest(round_trip, libero_root=LIBERO_ROOT)

    def test_v2_configs_exclude_sealed_holdout_before_file_reads(self) -> None:
        for name in ("v2_core.yaml", "v2_ood_l3c.yaml", "v2_small.yaml"):
            with self.subTest(config=name):
                config = generator.load_benchmark_config(ROOT / "configs" / "benchmark" / name)
                manifest = generator.build_benchmark_manifest(config, LIBERO_ROOT)
                object_ids = [
                    int(task["task_id"])
                    for task in manifest["tasks"]
                    if task["suite"] == "libero_object"
                ]
                self.assertTrue(object_ids)
                self.assertTrue(all(task_id in range(7) for task_id in object_ids))
                self.assertEqual(
                    manifest["sampling"]["exclude_task_ids"]["libero_object"],
                    [7, 8, 9],
                )
                self.assertFalse(any(
                    row["suite"] == "libero_object" and int(row["task_id"]) in {7, 8, 9}
                    for row in manifest["entries"]
                ))


if __name__ == "__main__":
    unittest.main()
