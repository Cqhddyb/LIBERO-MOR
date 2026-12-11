from __future__ import annotations

import inspect
import importlib.util
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

import numpy as np


os.environ.setdefault("NUMBA_DISABLE_JIT", "1")


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from libero.libero.benchmark.vla_policy import (  # noqa: E402
    AdapterVLAPolicy,
    ExternalCheckpointPolicy,
    MockVLAPolicy,
    PolicyPredictionFailure,
    VLAPolicy,
    create_policy,
)
evaluation_spec = importlib.util.spec_from_file_location(
    "test_vla_evaluation_runtime", ROOT / "scripts" / "evaluate_vla.py"
)
if evaluation_spec is None or evaluation_spec.loader is None:
    raise ImportError("could not load scripts/evaluate_vla.py")
evaluation = importlib.util.module_from_spec(evaluation_spec)
sys.modules[evaluation_spec.name] = evaluation
evaluation_spec.loader.exec_module(evaluation)
REQUIRED_RESULT_FIELDS = evaluation.REQUIRED_RESULT_FIELDS
_write_jsonl_row = evaluation._write_jsonl_row
execute_policy_episode = evaluation.execute_policy_episode
extract_robot_state = evaluation.extract_robot_state
pairing_key = evaluation.pairing_key
paired_policy_seed = evaluation.paired_policy_seed
deduplicate_clean_entries = evaluation.deduplicate_clean_entries
shard_entries = evaluation.shard_entries
validate_action = evaluation.validate_action


class PolicyInterfaceTest(unittest.TestCase):
    def test_public_predict_signature(self) -> None:
        parameters = list(inspect.signature(VLAPolicy.predict).parameters)
        self.assertEqual(
            parameters,
            ["self", "observation", "language_instruction", "robot_state"],
        )

    def test_mock_policy_returns_libero_action(self) -> None:
        policy = create_policy("mock")
        policy.reset()
        action = policy.predict({}, "instruction", {})
        np.testing.assert_array_equal(action, np.zeros(7, dtype=np.float32))

    def test_external_checkpoint_factory_receives_checkpoint_and_three_inputs(self) -> None:
        module = types.ModuleType("test_external_vla")

        class Policy:
            name = "external-test"

            def __init__(self, checkpoint_path: str):
                self.checkpoint_path = checkpoint_path
                self.inputs = None

            def reset(self):
                pass

            def predict(self, observation, language_instruction, robot_state):
                self.inputs = (observation, language_instruction, robot_state)
                return np.ones(7, dtype=np.float32)

        module.make = Policy
        sys.modules[module.__name__] = module
        try:
            policy = ExternalCheckpointPolicy(
                "test_external_vla:make", checkpoint_path="/tmp/model.ckpt"
            )
            obs = {"image": np.zeros((2, 2, 3), dtype=np.uint8)}
            state = {"joint": np.zeros(7)}
            np.testing.assert_array_equal(policy.predict(obs, "move", state), np.ones(7))
            self.assertEqual(policy.policy.checkpoint_path, "/tmp/model.ckpt")
            self.assertEqual(policy.policy.inputs[1], "move")
        finally:
            sys.modules.pop(module.__name__, None)

    def test_adapter_policy_uses_explicit_robot_state(self) -> None:
        class Adapter:
            name = "capture"

            def reset(self):
                pass

            def predict(self, observation):
                self.observation = observation
                return np.zeros(7, dtype=np.float32)

            def close(self):
                pass

        adapter = Adapter()
        policy = AdapterVLAPolicy(adapter)
        raw = {
            "agentview_image": np.zeros((2, 2, 3), dtype=np.uint8),
            "robot0_joint_pos": np.zeros(7, dtype=np.float32),
        }
        state = {"robot0_joint_pos": np.ones(7, dtype=np.float32)}
        policy.predict(raw, "move", state)
        np.testing.assert_array_equal(
            adapter.observation.raw["robot0_joint_pos"], np.ones(7, dtype=np.float32)
        )

    def test_action_validation_rejects_non_finite_or_wrong_shape(self) -> None:
        np.testing.assert_array_equal(validate_action(np.zeros(7)), np.zeros(7))
        with self.assertRaises(ValueError):
            validate_action(np.zeros(8))
        with self.assertRaises(ValueError):
            validate_action(np.array([0, 0, 0, 0, 0, 0, np.nan]))

    def test_robot_state_excludes_images(self) -> None:
        obs = {
            "agentview_image": np.zeros((8, 8, 3), dtype=np.uint8),
            "robot0_joint_pos": np.zeros(7, dtype=np.float32),
            "label": "ignored",
        }
        self.assertEqual(set(extract_robot_state(obs)), {"robot0_joint_pos"})

    def test_policy_seed_is_shared_across_variants_with_same_pairing_key(self) -> None:
        manifest = json.loads((ROOT / "benchmark_manifest.json").read_text(encoding="utf-8"))
        left = dict(manifest["entries"][0])
        right = dict(left)
        right["variant_id"] = "different-variant"
        right["kind"] = "occlusion"
        right["severity"] = 3
        right["seed"] = 123
        self.assertEqual(
            paired_policy_seed(left, "pi0.5"),
            paired_policy_seed(right, "pi0.5"),
        )
        self.assertNotEqual(
            paired_policy_seed(left, "pi0.5"),
            paired_policy_seed(left, "OpenVLA-OFT"),
        )


class PairedEvaluationTest(unittest.TestCase):
    class RecordingPolicy(MockVLAPolicy):
        name = "recording"

        def __init__(self):
            self.resets = 0
            self.calls = []

        def reset(self):
            self.resets += 1

        def predict(self, observation, language_instruction, robot_state):
            self.calls.append((observation, language_instruction, robot_state))
            return super().predict(observation, language_instruction, robot_state)

    class Environment:
        def __init__(self, entry: dict, clean: bool):
            self.entry = entry
            self.clean = clean
            self.language_instruction = entry["language_instruction"]
            self.check_calls = 0

        def reset(self, multimodal_episode_index: int):
            assert multimodal_episode_index == self.entry["episode"]
            return self._obs()

        def set_init_state(self, state):
            self.state = np.array(state, copy=True)
            return self._obs()

        def get_task_variant(self):
            return {
                "variant_id": self.entry["variant_id"],
                "kind": self.entry["kind"],
                "severity": self.entry["severity"],
                "seed": self.entry["seed"],
                "implementation_level": self.entry["implementation_level"],
                "protocol_parameters": self.entry["parameters"],
            }

        def step(self, action):
            self.action = action
            return self._obs(), 0.0, False, {}

        def check_success(self):
            self.check_calls += 1
            return False

        def get_perturbation_metadata(self):
            return {
                "variant_id": self.entry["variant_id"],
                "application": {self.entry["implementation_level"]: True},
            }

        @staticmethod
        def _obs():
            return {
                "agentview_image": np.zeros((8, 8, 3), dtype=np.uint8),
                "robot0_joint_pos": np.zeros(7, dtype=np.float32),
            }

    @classmethod
    def setUpClass(cls):
        manifest = json.loads((ROOT / "benchmark_manifest.json").read_text(encoding="utf-8"))
        cls.entry = manifest["entries"][0]

    def execute(self, condition: str, policy: VLAPolicy):
        return execute_policy_episode(
            self.entry,
            env=self.Environment(self.entry, condition == "clean"),
            init_states=np.zeros((50, 4), dtype=np.float64),
            policy=policy,
            policy_name=policy.name,
            condition=condition,
            max_steps=2,
            num_steps_wait=0,
            manifest_sha256="abc",
        )

    def test_clean_and_perturbed_rows_are_auditable_pair(self) -> None:
        policy = self.RecordingPolicy()
        clean = self.execute("clean", policy)
        perturbed = self.execute("perturbed", policy)
        self.assertEqual(policy.resets, 2)
        self.assertEqual(clean["variant_id"], f"clean:{self.entry['variant_id']}")
        self.assertEqual(perturbed["variant_id"], self.entry["variant_id"])
        self.assertEqual(clean["paired_variant_id"], perturbed["paired_variant_id"])
        self.assertEqual(clean["pairing_key"], pairing_key(self.entry))
        self.assertEqual(clean["pairing_key"], perturbed["pairing_key"])
        self.assertTrue(clean["execution_valid"])
        self.assertTrue(perturbed["execution_valid"])
        self.assertIsNone(clean["perturbation"])
        self.assertEqual(perturbed["perturbation"], self.entry["perturbation"])
        self.assertEqual(set(REQUIRED_RESULT_FIELDS) - set(clean), set())
        self.assertEqual(clean["policy_seed"], perturbed["policy_seed"])
        self.assertEqual(len(policy.calls[0]), 3)

    def test_jsonl_is_one_complete_object_per_episode(self) -> None:
        row = self.execute("clean", self.RecordingPolicy())
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "result.jsonl"
            with path.open("w", encoding="utf-8") as stream:
                _write_jsonl_row(stream, row)
            parsed = [json.loads(line) for line in path.read_text().splitlines()]
        self.assertEqual(len(parsed), 1)
        for field in REQUIRED_RESULT_FIELDS:
            self.assertIn(field, parsed[0])

    def test_policy_protocol_failure_is_a_valid_failed_rollout(self) -> None:
        class InvalidOutputPolicy(self.RecordingPolicy):
            def predict(self, observation, language_instruction, robot_state):
                del observation, language_instruction, robot_state
                raise PolicyPredictionFailure("out-of-vocabulary action token")

        perturbed = self.execute("perturbed", InvalidOutputPolicy())
        self.assertTrue(perturbed["execution_valid"])
        self.assertFalse(perturbed["success"])
        self.assertTrue(perturbed["success_checker_called"])
        self.assertIsNone(perturbed["error"])
        self.assertEqual(
            perturbed["policy_failure"]["type"],
            "PolicyPredictionFailure",
        )
        self.assertTrue(
            perturbed["multimodal"]["application"][self.entry["implementation_level"]]
        )

    def test_clean_baselines_are_deduplicated_and_sharded_without_overlap(self) -> None:
        manifest = json.loads((ROOT / "benchmark_manifest.json").read_text(encoding="utf-8"))
        selected = [
            entry for entry in manifest["entries"]
            if entry["suite"] == "libero_spatial"
            and entry["task_id"] == 0
            and entry["seed_index"] in (0, 1, 2)
        ]
        clean = deduplicate_clean_entries(selected)
        self.assertEqual(len(clean), 3)
        shards = [shard_entries(clean, num_shards=3, shard_index=index, clean=True) for index in range(3)]
        keys = [pairing_key(row) for shard in shards for row in shard]
        self.assertEqual(len(keys), 3)
        self.assertEqual(len({json.dumps(key, sort_keys=True) for key in keys}), 3)

    def test_perturbed_shards_cover_each_variant_once(self) -> None:
        manifest = json.loads((ROOT / "benchmark_manifest.json").read_text(encoding="utf-8"))
        selected = manifest["entries"][:17]
        shards = [shard_entries(selected, num_shards=3, shard_index=index, clean=False) for index in range(3)]
        ids = [row["variant_id"] for shard in shards for row in shard]
        self.assertEqual(set(ids), {row["variant_id"] for row in selected})
        self.assertEqual(len(ids), len(set(ids)))


if __name__ == "__main__":
    unittest.main()
