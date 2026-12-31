import importlib.util
import json
import sys
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))
spec = importlib.util.spec_from_file_location("preflight354", ROOT / "preflight.py")
preflight = importlib.util.module_from_spec(spec)
assert spec.loader is not None
sys.modules[spec.name] = preflight
spec.loader.exec_module(preflight)


class PreflightTests(unittest.TestCase):
    def _payload(self):
        action = preflight.ContinuousActionSpec(
            channel_names=("arm_x", "arm_y", "gripper"),
            low=(-1.0, -1.0, 0.0), high=(1.0, 1.0, 1.0),
        )
        camera = preflight.CameraBudgetSpec()
        return {
            "task": {"suite": "libero_goal", "task_id": 1,
                     "seed_index": 0, "init_state_id": 0},
            "action_spec": action.as_dict(),
            "camera_spec": camera.as_dict(),
            "external_policy": {
                "entrypoint": "policy.py", "policy_class": "Policy",
                "base_class": "BasePolicy", "runtime_revision": "runtime@abc",
                "policy_revision": "policy@def",
                "observation_keys": ["front_rgb", "proprio"],
                "observation_schema_sha256": "a" * 64,
                "action_schema_sha256": action.sha256,
                "camera_policy_sha256": camera.sha256,
                "service_endpoints_sha256": "b" * 64,
                "reset_policy": "budget_monotone_same_seed_replay",
            },
            "max_ticks": 280, "wall_budget_ms": 120000,
        }

    def test_manifest_is_admitted_without_running_a_policy(self):
        receipt = preflight.validate_manifest(self._payload())
        self.assertEqual(receipt["status"], "admissible_score_free")
        self.assertEqual(receipt["physical_trials"], 0)
        self.assertFalse(receipt["simulation_issued"])

    def test_sealed_task_and_digest_drift_fail_closed(self):
        bad = self._payload()
        bad["task"] = {"suite": "libero_object", "task_id": 7,
                       "seed_index": 0, "init_state_id": 0}
        with self.assertRaises(preflight.ProtocolError):
            preflight.validate_manifest(bad)
        bad = self._payload()
        bad["external_policy"]["camera_policy_sha256"] = "c" * 64
        with self.assertRaises(preflight.ProtocolError):
            preflight.validate_manifest(bad)

    def test_cli_rejects_malformed_manifest_without_side_effect(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "manifest.json"
            path.write_text(json.dumps({"task": {}}), encoding="utf-8")
            self.assertEqual(preflight.main([str(path)]), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
