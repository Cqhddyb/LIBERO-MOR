from __future__ import annotations

import importlib.util
import json
import sys
import unittest
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


runtime = load_module(
    "test_execution_runtime",
    ROOT / "libero" / "libero" / "envs" / "multimodal_perturbations.py",
)
engine = load_module("test_execution_engine", ROOT / "scripts" / "execute_benchmark.py")


class ManifestRuntimeContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.manifest = json.loads((ROOT / "benchmark_manifest.json").read_text(encoding="utf-8"))

    def entry(self, kind: str, severity: str = "medium") -> dict:
        return next(
            row for row in self.manifest["entries"]
            if row["kind"] == kind and row["severity_label"] == severity
        )

    def test_schedule_preserves_manifest_identity_and_parameters(self) -> None:
        entry = self.entry("camera_pose_shift")
        scheduled = runtime.PerturbationSchedule([entry], seed=2026).for_episode(entry["episode"])
        self.assertEqual(scheduled["variant_id"], entry["variant_id"])
        self.assertEqual(scheduled["seed"], entry["seed"])
        self.assertEqual(scheduled["parameters"], entry["parameters"])
        self.assertEqual(scheduled["severity_label"], entry["severity_label"])

    def test_task_variant_uses_manifest_parameters(self) -> None:
        checks = {
            "camera_pose_shift": ("scene", "camera_translation_max_m", 0.03),
            "joint_state_noise": ("state", "joint_position_std_rad", 0.03),
            "missing_proprioception": ("sensor", "missing_probability", 0.50),
            "action_delay": ("actuator", "delay_steps", 3),
            "distractor_object": ("scene", "num_objects", 3),
        }
        for kind, (section, parameter, expected) in checks.items():
            with self.subTest(kind=kind):
                entry = self.entry(kind)
                variant = runtime.generate_task_variant(
                    entry["bddl_file"], entry["language_instruction"], entry
                )
                self.assertEqual(variant.variant_id, entry["variant_id"])
                self.assertEqual(variant.protocol_parameters, entry["parameters"])
                self.assertEqual(getattr(variant, section)[parameter], expected)

    def test_language_variant_uses_fixed_protocol_probability(self) -> None:
        entry = self.entry("paraphrase", "hard")
        variant = runtime.generate_task_variant(
            entry["bddl_file"], entry["language_instruction"], entry
        )
        self.assertEqual(variant.protocol_parameters["synonym_replacement_probability"], 0.85)
        self.assertNotEqual(variant.language_instruction, entry["language_instruction"])

    def test_paired_state_restarts_policy_visible_temporal_clock(self) -> None:
        controller = runtime.MultimodalPerturbationController.__new__(
            runtime.MultimodalPerturbationController
        )
        controller.step_index = 4
        controller.previous_obs = {"image": np.ones((1,), dtype=np.float32)}
        controller.action_queue = [np.ones(7, dtype=np.float32)]
        controller._image_cache = {"mask": np.ones((1,), dtype=bool)}
        controller.stats = {
            "steps": 4,
            "application": {
                "scene": True, "task": True, "state": True,
                "sensor": True, "actuator": True,
            },
        }
        controller.prepare_paired_init_state()
        self.assertEqual(controller.step_index, 0)
        self.assertEqual(controller.previous_obs, {})
        self.assertEqual(controller.action_queue, [])
        self.assertEqual(controller._image_cache, {})
        self.assertEqual(controller.stats["steps"], 0)
        self.assertTrue(controller.stats["application"]["scene"])
        self.assertTrue(controller.stats["application"]["task"])
        self.assertFalse(controller.stats["application"]["sensor"])


class EntrySelectionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.manifest = json.loads((ROOT / "benchmark_manifest.json").read_text(encoding="utf-8"))

    def test_default_validation_selection_covers_five_modalities(self) -> None:
        selected = engine.select_entries(
            self.manifest["entries"],
            max_episodes=5,
            selection="balanced",
            modalities=engine.DEFAULT_MODALITIES,
            severities=("easy",),
            seed_indices=(0,),
        )
        self.assertEqual(len(selected), 5)
        self.assertEqual(
            [row["perturbation"]["modality"] for row in selected],
            list(engine.DEFAULT_MODALITIES),
        )
        self.assertEqual({row["suite"] for row in selected}, {"libero_spatial"})
        self.assertEqual({row["task_id"] for row in selected}, {0})
        self.assertEqual({row["init_state_id"] for row in selected}, {44})

    def test_explicit_variant_selection(self) -> None:
        wanted = self.manifest["entries"][123]
        selected = engine.select_entries(
            self.manifest["entries"],
            max_episodes=1,
            variant_ids=(wanted["variant_id"],),
        )
        self.assertEqual([row["variant_id"] for row in selected], [wanted["variant_id"]])

    def test_unfiltered_balanced_order_starts_with_easy_seed_zero(self) -> None:
        selected = engine.select_entries(
            self.manifest["entries"],
            max_episodes=5,
            selection="balanced",
            modalities=engine.DEFAULT_MODALITIES,
        )
        self.assertEqual({row["severity_label"] for row in selected}, {"easy"})
        self.assertEqual({row["seed_index"] for row in selected}, {0})

    def test_balanced_22_covers_each_perturbation_once(self) -> None:
        selected = engine.select_entries(
            self.manifest["entries"],
            max_episodes=22,
            selection="balanced",
            modalities=engine.DEFAULT_MODALITIES,
        )
        self.assertEqual(len(selected), 22)
        self.assertEqual({row["kind"] for row in selected}, set(engine.manifest_api.ALL_PERTURBATIONS))
        self.assertEqual({row["severity_label"] for row in selected}, {"easy"})
        self.assertEqual({row["seed_index"] for row in selected}, {0})


class ExecutionResultTest(unittest.TestCase):
    class Adapter:
        def reset(self) -> None:
            pass

        def predict(self, _observation):
            return np.zeros(7, dtype=np.float32)

    class Environment:
        language_instruction = "test instruction"

        def __init__(self, entry: dict) -> None:
            self.entry = entry
            self.check_calls = 0
            self.steps = 0

        def reset(self, multimodal_episode_index: int):
            assert multimodal_episode_index == self.entry["episode"]
            return {"agentview_image": np.zeros((8, 8, 3), dtype=np.uint8)}

        def get_task_variant(self):
            return {
                "variant_id": self.entry["variant_id"],
                "kind": self.entry["kind"],
                "severity": self.entry["severity"],
                "seed": self.entry["seed"],
                "implementation_level": self.entry["implementation_level"],
                "protocol_parameters": self.entry["parameters"],
            }

        def set_init_state(self, _state):
            return {"agentview_image": np.zeros((8, 8, 3), dtype=np.uint8)}

        def step(self, _action):
            self.steps += 1
            return {"agentview_image": np.zeros((8, 8, 3), dtype=np.uint8)}, 0.0, False, {}

        def check_success(self):
            self.check_calls += 1
            return False

        def get_perturbation_metadata(self):
            level = self.entry["implementation_level"]
            return {"application": {level: True}}

    def test_success_comes_from_original_checker_and_result_is_auditable(self) -> None:
        manifest = json.loads((ROOT / "benchmark_manifest.json").read_text(encoding="utf-8"))
        entry = manifest["entries"][0]
        env = self.Environment(entry)
        result = engine._execute_episode(
            entry,
            env=env,
            init_states=np.zeros((50, 4), dtype=np.float64),
            adapter=self.Adapter(),
            policy_name="test",
            max_steps=2,
            num_steps_wait=0,
            make_vla_observation=lambda obs, language: (obs, language),
        )
        self.assertTrue(result["execution_valid"])
        self.assertFalse(result["success"])
        self.assertTrue(result["success_checker_called"])
        self.assertEqual(env.check_calls, 1)
        self.assertEqual(result["steps"], 2)
        self.assertTrue(all(result["stages"].values()))


if __name__ == "__main__":
    unittest.main()
