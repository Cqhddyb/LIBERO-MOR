from __future__ import annotations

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

from libero.libero.benchmark.models import (  # noqa: E402
    MODEL_POLICY_CLASSES,
    canonical_model_id,
    create_model_policy,
)
from libero.libero.benchmark.models.base import (  # noqa: E402
    ModelDependencyError,
    checkpoint_provenance,
    sha256_path,
)
from libero.libero.benchmark.models.registry import (  # noqa: E402
    compatibility_report,
    create_registered_policy,
    load_model_registry,
)
from libero.libero.benchmark.vla_policy import VLAPolicy, create_policy  # noqa: E402


class ModelRegistryTest(unittest.TestCase):
    def test_registry_declares_all_eight_models_and_required_fields(self) -> None:
        registry = load_model_registry(ROOT / "configs" / "model_registry.yaml")
        self.assertEqual(set(registry["models"]), set(MODEL_POLICY_CLASSES))
        required = {
            "name", "type", "checkpoint", "observation_adapter",
            "action_adapter", "language_adapter",
        }
        for model_id, spec in registry["models"].items():
            self.assertTrue(required.issubset(spec), model_id)
            self.assertEqual(spec["action_dim"], 7)
            self.assertEqual(spec["action_range"], [-1.0, 1.0])

    def test_aliases_resolve_to_canonical_models(self) -> None:
        self.assertEqual(canonical_model_id("OpenVLA-OFT"), "openvla_oft")
        self.assertEqual(canonical_model_id("pi0.5"), "pi05")
        self.assertEqual(canonical_model_id("GR00T-N1"), "groot_n1")
        self.assertEqual(canonical_model_id("UniVLA"), "univla")

    def test_public_policy_factory_exposes_every_registered_model(self) -> None:
        for model_id in MODEL_POLICY_CLASSES:
            policy = create_policy(model_id)
            self.assertIsInstance(policy, VLAPolicy)
            self.assertTrue(callable(policy.load_checkpoint))

    def test_static_compatibility_report_does_not_load_checkpoints(self) -> None:
        registry_path = ROOT / "configs" / "model_registry.yaml"
        registry = load_model_registry(registry_path)
        report = compatibility_report(registry, registry_path=registry_path)
        self.assertEqual(len(report["models"]), 8)
        self.assertTrue(all(item["io"]["action_dim"] == 7 for item in report["models"].values()))
        self.assertTrue(all(item["io"]["action_shape"] == [7] for item in report["models"].values()))
        self.assertTrue(all("image_shape" in item["io"]["observation"] for item in report["models"].values()))
        self.assertTrue(all("frequency" in item["io"] for item in report["models"].values()))
        self.assertTrue(all(item["checkpoint_hash"] is None for item in report["models"].values()))
        self.assertFalse(any(item["status"] == "ready_for_smoke" for item in report["models"].values()))

    def test_external_model_hook_uses_uniform_observation_and_action_contract(self) -> None:
        module = types.ModuleType("test_model_registry_external")

        class Backend:
            def __init__(self, checkpoint_path: str):
                self.checkpoint_path = checkpoint_path

            def reset(self):
                pass

            def predict(self, observation):
                self.observation = observation
                return np.arange(7, dtype=np.float32) / 10.0

        module.make = Backend
        sys.modules[module.__name__] = module
        try:
            policy = create_model_policy(
                "octo", checkpoint_path="/tmp/octo.ckpt",
                adapter_target="test_model_registry_external:make",
            )
            policy.reset()
            action = policy.predict(
                {"agentview_image": np.zeros((4, 4, 3), dtype=np.uint8)},
                "put the bowl on the plate",
                {"robot0_joint_pos": np.zeros(7, dtype=np.float32)},
            )
            np.testing.assert_allclose(action, np.arange(7, dtype=np.float32) / 10.0)
            self.assertEqual(policy.backend.model.checkpoint_path, "/tmp/octo.ckpt")
            self.assertEqual(policy.compatibility()["action_dim"], 7)
        finally:
            sys.modules.pop(module.__name__, None)

    def test_missing_checkpoint_is_structured(self) -> None:
        policy = create_model_policy("univla")
        with self.assertRaises(ModelDependencyError) as context:
            policy.reset()
        self.assertEqual(context.exception.code, "missing_checkpoint")

    def test_checkpoint_provenance_hashes_files(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "checkpoint.bin"
            path.write_bytes(b"model-weights")
            self.assertEqual(sha256_path(path), __import__("hashlib").sha256(b"model-weights").hexdigest())
            provenance = checkpoint_provenance("Octo", path, source="test", commit="abc")
            self.assertEqual(provenance["checkpoint_hash"], sha256_path(path))
            self.assertEqual(provenance["commit"], "abc")
            self.assertEqual(provenance["source"], "test")


if __name__ == "__main__":
    unittest.main()
