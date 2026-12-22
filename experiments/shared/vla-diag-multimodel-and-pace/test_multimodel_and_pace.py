from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

import numpy as np

from pace_engine import (
    PaceClosedLoopControllerAdapter,
    aggregate_pace_tracks,
    make_zero_delta_hold_action,
)


class TestPaceEngineAndHoldPolicy(unittest.TestCase):
    def test_zero_delta_hold_preserves_gripper_sign(self) -> None:
        a_close = make_zero_delta_hold_action(0.8)
        a_open = make_zero_delta_hold_action(-0.4)
        np.testing.assert_allclose(a_close, np.array([0, 0, 0, 0, 0, 0, 1.0], dtype=np.float32))
        np.testing.assert_allclose(a_open, np.array([0, 0, 0, 0, 0, 0, -1.0], dtype=np.float32))

    def test_lockstep_vs_realtime_starvation_and_obs_age(self) -> None:
        # Chunk size 2, wall-clock inference 170 ms -> ceil(170/50) = 4 steps -> 3 starvation hold steps!
        def _slow_chunk_fn(_obs):
            return np.array([[0.5, 0, 0, 0, 0, 0, 1.0], [0.4, 0, 0, 0, 0, 0, 1.0]], dtype=np.float32), 170.0

        lock = PaceClosedLoopControllerAdapter(_slow_chunk_fn, mode="lockstep")
        rt = PaceClosedLoopControllerAdapter(_slow_chunk_fn, mode="pace_budgeted_realtime")

        lock_acts = [lock({"instruction": "x"}) for _ in range(6)]
        rt_acts = [rt({"instruction": "x"}) for _ in range(6)]

        self.assertAlmostEqual(float(lock_acts[0][0]), 0.5, places=5)
        # In realtime 170ms inference, steps 1, 2, 3 are queue-starved zero-delta holds; step 4 executes 0.5!
        for s in range(3):
            self.assertAlmostEqual(float(rt_acts[s][0]), 0.0, places=5)
        self.assertAlmostEqual(float(rt_acts[3][0]), 0.5, places=5)
        self.assertAlmostEqual(float(rt_acts[4][0]), 0.4, places=5)

        t_lock = lock.episode_telemetry(c3a_trigger_step=2)
        t_rt = rt.episode_telemetry(c3a_trigger_step=2)
        self.assertEqual(t_lock["starvation_steps"], 0)
        self.assertEqual(t_rt["starvation_steps"], 4)
        self.assertGreater(t_rt["mean_observation_age_ms"], t_lock["mean_observation_age_ms"])
        self.assertGreater(t_rt["recovery_reaction_time_ms"], t_lock["recovery_reaction_time_ms"])

    def test_aggregate_pace_tracks_schema(self) -> None:
        fake_lock = [{
            "score": {"strict": True},
            "pace_telemetry": {
                "replan_latencies_ms": [40.0, 42.0],
                "total_infer_wall_ms": 82.0,
                "simulated_physical_ms": 1000.0,
                "mean_observation_age_ms": 25.0,
                "starvation_steps": 0,
                "n_steps": 20,
                "recovery_reaction_time_ms": 50.0,
            },
        }]
        fake_rt = [{
            "score": {"strict": False},
            "pace_telemetry": {
                "replan_latencies_ms": [260.0, 270.0],
                "total_infer_wall_ms": 530.0,
                "simulated_physical_ms": 1000.0,
                "mean_observation_age_ms": 285.0,
                "starvation_steps": 10,
                "n_steps": 20,
                "recovery_reaction_time_ms": 310.0,
            },
        }]
        agg = aggregate_pace_tracks(
            {"lockstep": fake_lock, "pace_budgeted_realtime": fake_rt},
            hardware_disclosure={"gpu_model": "RTX 4090"},
        )
        self.assertEqual(agg["status"], "evaluated")
        self.assertEqual(agg["lockstep_sr"], 1.0)
        self.assertEqual(agg["pace_budgeted_sr"], 0.0)
        self.assertEqual(agg["pace_drop_pp"], 100.0)
        self.assertAlmostEqual(agg["queue_starvation_rate"], 0.5, places=5)


if __name__ == "__main__":
    unittest.main()
