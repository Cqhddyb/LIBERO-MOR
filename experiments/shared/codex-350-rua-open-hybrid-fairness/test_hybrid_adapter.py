from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def _load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module

profile_mod = _load("open_hybrid_profile")
adapter_mod = _load("hybrid_adapter")

ACTION_SCHEMA = {
    "representation": "continuous_vector",
    "dtype": "float32",
    "dimension": 3,
    "low": [-1.0] * 3,
    "high": [1.0] * 3,
    "frame": "eef_local_gripper",
}


def _profile(track="hybrid_reclaim", *, block_ticks=1, max_ticks=2):
    return profile_mod.HybridProfile(
        task={"suite": "libero_goal", "task_id": 2, "seed_index": 3,
              "init_state_id": 5},
        manifest_sha256="a" * 64,
        track=track,
        action_schema=ACTION_SCHEMA,
        observation_keys=("front_rgb", "wrist_rgb", "proprio"),
        observation_schema_sha256="b" * 64,
        action_schema_sha256="c" * 64,
        rate_hz=20,
        block_ticks=block_ticks,
        max_ticks=max_ticks,
        wall_budget_ms=120000,
    )


class HybridAdapterTest(unittest.TestCase):
    def test_direct_track_captures_once_and_preserves_continuous_action(self):
        seen = []
        dispatches = []

        def capture(tick):
            seen.append(tick)
            return {"snapshot_id": f"s-{tick}", "instance_id": "i0",
                    "keys": ("front_rgb", "wrist_rgb", "proprio")}

        adapter = adapter_mod.OpenRUAHybridAdapter(
            _profile("direct"), capture=capture,
            brain=lambda obs: [0.1, 0.2, 0.3],
            cerebellum=lambda obs: [0.3, 0.2, 0.1],
            dispatch=lambda action: dispatches.append(tuple(action)) or
                                   {"execution_status": "executed", "executed_steps": 1},
            selector=lambda tick, obs, proposals: "cerebellum",
        )
        row = adapter.step(0)
        self.assertEqual(seen, [0])
        self.assertEqual(dispatches, [(0.1, 0.2, 0.3)])
        self.assertEqual(row["writer"], "brain")
        self.assertEqual(row["observation"]["capture_count"], 1)
        self.assertEqual(len(adapter.trace), 1)

    def test_hybrid_selector_runs_only_at_block_openings(self):
        calls = []
        choices = iter(("brain", "cerebellum"))
        adapter = adapter_mod.OpenRUAHybridAdapter(
            _profile("hybrid_reclaim", block_ticks=2, max_ticks=4),
            capture=lambda tick: {"snapshot_id": f"s-{tick}",
                                  "instance_id": "i0",
                                  "keys": ("front_rgb", "wrist_rgb", "proprio")},
            brain=lambda obs: [0.0, 0.0, 0.0],
            cerebellum=lambda obs: [0.1, 0.1, 0.1],
            dispatch=lambda action: {"execution_status": "executed", "executed_steps": 1},
            selector=lambda tick, obs, proposals: calls.append(tick) or next(choices),
        )
        rows = [adapter.step(i) for i in range(4)]
        self.assertEqual(calls, [0, 2])
        self.assertEqual([row["writer"] for row in rows],
                         ["brain", "brain", "cerebellum", "cerebellum"])

    def test_dispatch_exception_is_unknown_and_not_retried(self):
        calls = []

        def dispatch(action):
            calls.append(tuple(action))
            raise RuntimeError("lost receipt")

        adapter = adapter_mod.OpenRUAHybridAdapter(
            _profile("direct"),
            capture=lambda tick: {"snapshot_id": f"s-{tick}",
                                  "instance_id": "i0",
                                  "keys": ("front_rgb", "wrist_rgb", "proprio")},
            brain=lambda obs: [0.0, 0.0, 0.0],
            cerebellum=lambda obs: [0.0, 0.0, 0.0],
            dispatch=dispatch,
        )
        row = adapter.step(0)
        self.assertEqual(row["execution_status"], "unknown_execution")
        self.assertEqual(row["executed_steps"], 0)
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(adapter.trace), 1)

    def test_skill_only_output_is_rejected_before_dispatch(self):
        dispatches = []
        adapter = adapter_mod.OpenRUAHybridAdapter(
            _profile("direct"),
            capture=lambda tick: {"snapshot_id": f"s-{tick}",
                                  "instance_id": "i0",
                                  "keys": ("front_rgb", "wrist_rgb", "proprio")},
            brain=lambda obs: ["skill", "place"],
            cerebellum=lambda obs: [0.0, 0.0, 0.0],
            dispatch=lambda action: dispatches.append(action) or
                                   {"execution_status": "executed", "executed_steps": 1},
        )
        with self.assertRaises(profile_mod.ContractError):
            adapter.step(0)
        self.assertEqual(dispatches, [])
        self.assertEqual(adapter.trace, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
