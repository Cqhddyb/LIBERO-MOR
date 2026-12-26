import importlib.util
import json
import unittest
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("parity_debug", HERE / "parity_debug.py")
mod = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(mod)


class ParityDebugUnitTest(unittest.TestCase):
    def test_compare_arrays_reports_first_mismatch(self):
        left = {"qpos": np.array([0.0, 1.0]), "ctrl": np.array([2.0])}
        right = {"qpos": np.array([0.0, 1.25]), "ctrl": np.array([2.0])}
        result = mod._compare_arrays(left, right)
        self.assertFalse(result["exact"])
        self.assertEqual(result["fields"]["qpos"]["first_mismatch_index"], [1])
        self.assertAlmostEqual(result["fields"]["qpos"]["max_abs_delta"], 0.25)

    def test_compare_runs_requires_same_success_and_terminal_state(self):
        state = {"qpos": np.array([1.0])}
        run = {
            "settled": {"state": state, "obs": {"sha256": "x"}},
            "steps": [{"state": state, "obs": {"sha256": "x"}}],
            "terminal": {"state": state},
            "success": True,
        }
        result = mod._compare_runs(run, run)
        self.assertTrue(result["terminal_state_exact"])
        self.assertTrue(result["success_exact"])
        self.assertIsNone(result["first_divergence"])

    def test_sealed_task_guard_is_explicit(self):
        self.assertEqual(mod.SEALED_OBJECT_TASKS, {7, 8, 9})

    def test_replay_restores_production_policy_seed_boundary(self):
        import hashlib
        import importlib.util
        import sys
        replay_path = HERE.parent / "codex-039-pi05-openpi-compat" / "replay_cpu.py"
        spec = importlib.util.spec_from_file_location("codex039_replay_cpu_for_065", replay_path)
        replay = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        sys.modules[spec.name] = replay
        spec.loader.exec_module(replay)
        row = {
            "policy_name": "pi05-codex061-real-jax",
            "suite": "libero_goal",
            "task_id": 0,
            "seed_index": 0,
            "init_state_id": 41,
        }
        token = "|".join(("mrb-policy-seed-v1", row["policy_name"], row["suite"], "0", "0", "41"))
        expected = int.from_bytes(hashlib.sha256(token.encode()).digest()[:4], "big")
        self.assertEqual(replay._policy_runtime_seed(row), expected)


if __name__ == "__main__":
    unittest.main()

