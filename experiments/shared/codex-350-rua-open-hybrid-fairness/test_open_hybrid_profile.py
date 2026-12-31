from __future__ import annotations

import hashlib
import importlib.util
import sys
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("open_hybrid_profile", HERE / "open_hybrid_profile.py")
assert spec and spec.loader
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)

ACTION_SCHEMA = {
    "representation": "continuous_vector",
    "dtype": "float32",
    "dimension": 7,
    "low": [-1.0] * 7,
    "high": [1.0] * 7,
    "frame": "eef_local_gripper",
}


def _profile(track="hybrid_reclaim", *, call_schedule="serial"):
    return mod.HybridProfile(
        task={"suite": "libero_goal", "task_id": 2, "seed_index": 3,
              "init_state_id": 5},
        manifest_sha256="a" * 64,
        track=track,
        action_schema=ACTION_SCHEMA,
        observation_keys=("front_rgb", "wrist_rgb", "proprio"),
        observation_schema_sha256="b" * 64,
        action_schema_sha256="c" * 64,
        rate_hz=20,
        block_ticks=1,
        max_ticks=2,
        wall_budget_ms=120000,
        call_schedule=call_schedule,
    )


def _tick(profile, *, tick=0, status="executed", capture_count=1, fresh=True,
          clock=None, writer="brain", action=None):
    action = list(action or [0.0] * 7)
    action_digest = mod.digest(action)
    snapshot = f"frame-{tick:03d}"
    return {
        "tick": tick,
        "request_id": f"req-{tick}",
        "observation": {
            "capture_count": capture_count,
            "fresh": fresh,
            "frame_index": tick,
            "instance_id": "instance-0",
            "source_stamp": {"instance_id": "instance-0", "tick": tick},
            "snapshot_id": snapshot,
            "brain_snapshot_id": snapshot,
            "cerebellum_snapshot_id": snapshot,
            "keys": list(profile.observation_keys),
        },
        "proposals": [
            {"actor": "brain", "action_digest": action_digest},
            {"actor": "cerebellum", "action_digest": action_digest},
        ],
        "writer": writer,
        "action": action,
        "action_digest": action_digest,
        "admitted_steps": 1,
        "executed_steps": 1 if status == "executed" else 0,
        "execution_status": status,
        "clock": clock or {
            "capture_ms": 2.0,
            "brain_ms": 8.0,
            "cerebellum_ms": 5.0,
            "dispatch_ms": 1.0,
            "control_ms": 16.0,
        },
    }


class OpenHybridProfileTest(unittest.TestCase):
    def test_contract_is_score_free_and_exposes_four_tracks(self):
        contract = mod.contract()
        self.assertEqual(contract["protocol"], mod.PROTOCOL)
        self.assertEqual(contract["tracks"], list(mod.TRACKS))
        self.assertTrue(contract["continuous_action_required"])
        self.assertEqual(contract["score_boundary"]["physical_trials"], 0)
        self.assertEqual(contract["score_boundary"]["model_scores"], 0)

    def test_continuous_action_is_validated_without_lossy_coercion(self):
        self.assertEqual(len(mod.normalize_action([0.1] * 7, ACTION_SCHEMA)), 7)
        with self.assertRaises(mod.ContractError):
            mod.normalize_action(["skill:place"], ACTION_SCHEMA)
        with self.assertRaises(mod.ContractError):
            mod.normalize_action([0.0] * 6, ACTION_SCHEMA)
        with self.assertRaises(mod.ContractError):
            mod.normalize_action([float("nan")] + [0.0] * 6, ACTION_SCHEMA)
        with self.assertRaises(mod.ContractError):
            mod.normalize_action([1.01] + [0.0] * 6, ACTION_SCHEMA)

    def test_instance_source_stamp_is_bound_to_the_current_tick(self):
        profile = _profile()
        bad = _tick(profile)
        bad["observation"]["source_stamp"]["instance_id"] = "instance-1"
        with self.assertRaises(mod.ContractError):
            mod.validate_tick(bad, profile)
        other = _tick(profile, tick=1)
        other["observation"]["instance_id"] = "instance-1"
        other["observation"]["source_stamp"] = {"instance_id": "instance-1", "tick": 1}
        with self.assertRaises(mod.ContractError):
            mod.validate_trace([_tick(profile), other], profile)

    def test_one_fresh_cached_packet_is_shared_by_both_workers(self):
        profile = _profile()
        normalized = mod.validate_tick(_tick(profile), profile)
        self.assertEqual(normalized["observation"]["capture_count"], 1)
        with self.assertRaises(mod.ContractError):
            mod.validate_tick(_tick(profile, capture_count=2), profile)
        with self.assertRaises(mod.ContractError):
            bad = _tick(profile)
            bad["observation"]["cerebellum_snapshot_id"] = "other"
            mod.validate_tick(bad, profile)
        with self.assertRaises(mod.ContractError):
            mod.validate_tick(_tick(profile, fresh=False), profile)

    def test_serial_clock_charges_capture_both_calls_and_dispatch(self):
        profile = _profile(call_schedule="serial")
        mod.validate_tick(_tick(profile), profile)
        with self.assertRaises(mod.ContractError):
            mod.validate_tick(_tick(profile, clock={
                "capture_ms": 2.0, "brain_ms": 8.0, "cerebellum_ms": 5.0,
                "dispatch_ms": 1.0, "control_ms": 15.9,
            }), profile)

    def test_parallel_clock_uses_the_longer_actor_call_not_sum(self):
        profile = _profile(call_schedule="parallel")
        mod.validate_tick(_tick(profile, clock={
            "capture_ms": 2.0, "brain_ms": 8.0, "cerebellum_ms": 5.0,
            "dispatch_ms": 1.0, "control_ms": 11.0,
        }), profile)

    def test_selected_writer_must_have_proposed_the_continuous_action(self):
        profile = _profile()
        bad = _tick(profile, writer="cerebellum")
        bad["proposals"][1]["action_digest"] = mod.digest([0.25] * 7)
        with self.assertRaises(mod.ContractError):
            mod.validate_tick(bad, profile)

    def test_unknown_execution_is_preserved_but_not_score_eligible(self):
        profile = _profile()
        row = _tick(profile, status="unknown_execution")
        mod.validate_tick(row, profile)
        decision = mod.score_eligibility([row, _tick(profile, tick=1)], profile=profile,
                                         independent_check_passed=True)
        self.assertFalse(decision["eligible"])
        self.assertIn("unknown_or_rejected_execution", decision["reasons"])

    def test_comparison_requires_same_task_schema_budget_and_cache_policy(self):
        a = _profile("direct")
        b = _profile("hybrid_reclaim")
        self.assertTrue(mod.compare_profiles(a, b)["comparable"])
        different = mod.HybridProfile(
            task={"suite": "libero_goal", "task_id": 9, "seed_index": 3,
                  "init_state_id": 5},
            manifest_sha256="a" * 64, track="hybrid_reclaim",
            action_schema=ACTION_SCHEMA, observation_keys=a.observation_keys,
            observation_schema_sha256="b" * 64,
            action_schema_sha256="c" * 64, rate_hz=20, block_ticks=1,
        max_ticks=2, wall_budget_ms=120000,
        )
        result = mod.compare_profiles(a, different)
        self.assertFalse(result["comparable"])
        self.assertIn("task_binding_mismatch", result["reasons"])

    def test_score_boundary_stays_zero_even_when_a_trace_is_admissible(self):
        profile = _profile()
        trace = [_tick(profile, tick=0), _tick(profile, tick=1)]
        decision = mod.score_eligibility(trace, profile=profile,
                                         independent_check_passed=True)
        self.assertTrue(decision["eligible"])
        self.assertEqual(decision["score_boundary"]["physical_trials"], 0)
        self.assertEqual(decision["score_boundary"]["model_scores"], 0)

    def test_track_and_block_semantics_are_enforced(self):
        direct = _profile("direct")
        trace = [_tick(direct, tick=0), _tick(direct, tick=1)]
        mod.validate_trace(trace, direct)
        with self.assertRaises(mod.ContractError):
            mod.validate_trace([_tick(direct, tick=0),
                                _tick(direct, tick=1, writer="cerebellum")], direct)
        block_profile = mod.HybridProfile(
            task=direct.task, manifest_sha256=direct.manifest_sha256,
            track="hybrid_reclaim", action_schema=ACTION_SCHEMA,
            observation_keys=direct.observation_keys,
            observation_schema_sha256=direct.observation_schema_sha256,
            action_schema_sha256=direct.action_schema_sha256, rate_hz=20,
            block_ticks=2, max_ticks=4, wall_budget_ms=120000,
        )
        mod.validate_trace([_tick(block_profile, tick=0, writer="brain"),
                            _tick(block_profile, tick=1, writer="brain"),
                            _tick(block_profile, tick=2, writer="cerebellum"),
                            _tick(block_profile, tick=3, writer="cerebellum")],
                           block_profile)
        with self.assertRaises(mod.ContractError):
            mod.validate_trace([_tick(block_profile, tick=0, writer="brain"),
                                _tick(block_profile, tick=1, writer="cerebellum"),
                                _tick(block_profile, tick=2, writer="cerebellum"),
                                _tick(block_profile, tick=3, writer="cerebellum")],
                               block_profile)

    def test_sealed_task_is_rejected_before_any_worker_can_run(self):
        with self.assertRaises(mod.ContractError):
            mod.HybridProfile(
                task={"suite": "libero_object", "task_id": 7,
                      "seed_index": 0, "init_state_id": 0},
                manifest_sha256="a" * 64, track="direct",
                action_schema=ACTION_SCHEMA,
                observation_keys=("front_rgb",),
                observation_schema_sha256="b" * 64,
                action_schema_sha256="c" * 64, rate_hz=20,
                block_ticks=1, max_ticks=1, wall_budget_ms=120000,
            )

    def test_action_digest_uses_exact_continuous_vector(self):
        profile = _profile()
        row = _tick(profile, action=[0.1] * 7)
        self.assertEqual(row["action_digest"], hashlib.sha256(
            b"[0.1,0.1,0.1,0.1,0.1,0.1,0.1]"
        ).hexdigest())
        mod.validate_tick(row, profile)


if __name__ == "__main__":
    unittest.main(verbosity=2)








