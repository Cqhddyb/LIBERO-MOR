from __future__ import annotations

import copy
import importlib.util
from pathlib import Path
import sys
import unittest


HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("open_rua_hybrid", HERE / "open_rua_hybrid_conformance.py")
assert spec is not None and spec.loader is not None
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)


class OpenRuaHybridTests(unittest.TestCase):
    def setUp(self):
        self.action = mod.ActionSpec(
            ("left_x", "right_x"), (-1.0, -1.0), (1.0, 1.0)
        )
        self.camera = {
            "mode": "one_capture_shared_packet",
            "max_physical_reads_per_tick": 1,
            "count_acquisition_in_control_clock": True,
        }
        self.manifest = {
            "entrypoint": "policy.py",
            "policy_class": "Policy",
            "base_class": "BasePolicy",
            "runtime_revision": "runtime@homeparty-adapter-v1",
            "policy_revision": "policy@fixture-v1",
            "observation_keys": ["rgb"],
            "observation_schema_sha256": "a" * 64,
            "action_schema_sha256": self.action.sha256,
            "camera_policy_sha256": mod.digest(self.camera),
            "service_endpoints_sha256": "b" * 64,
            "reset_policy": "budget_monotone_same_seed_replay",
        }

    def packet(self, tick):
        return {
            "instance_id": "inst0",
            "tick": tick,
            "source_stamp": f"source-{tick}",
            "snapshot_id": f"snapshot-{tick}",
            "observation_schema_sha256": self.manifest["observation_schema_sha256"],
            "available_keys": ["rgb"],
            "consumers": {
                "brain": {
                    "instance_id": "inst0", "tick": tick,
                    "snapshot_id": f"snapshot-{tick}", "source_stamp": f"source-{tick}",
                },
                "cerebellum": {
                    "instance_id": "inst0", "tick": tick,
                    "snapshot_id": f"snapshot-{tick}", "source_stamp": f"source-{tick}",
                },
            },
            "camera": {
                "tick": tick,
                "physical_reads": 1,
                "cache_hits": 1,
                "read_requests": 2,
                "capture_id": f"capture-{tick}",
                "physical_read_id": f"physical-{tick}",
                "frame_ids": [f"frame-{tick}", f"frame-{tick}"],
                "fresh_capture": True,
                "charged_to_control_clock": True,
            },
        }

    def clock(self, *, undercount=False):
        return {
            "acquisition_ms": 1.0,
            "brain_ms": 2.0,
            "cerebellum_ms": 3.0,
            "dispatch_ms": 4.0,
            "control_ms": 9.0 if undercount else 10.0,
            "clock_basis": "acquisition+brain+cerebellum+dispatch",
        }

    def tick(self, tick, *, path="direct", owner="brain", handoff=None,
             status="executed", undercount=False):
        return {
            "tick": tick,
            "request_id": f"request-{tick}",
            "source_stamp": f"source-{tick}",
            "control_path": path,
            "owner": owner,
            "observation": self.packet(tick),
            "clock": self.clock(undercount=undercount),
            "action": [0.1, -0.1],
            "handoff": handoff,
            "execution_status": status,
        }

    def trace(self, ticks, *, mode="exam", compatibility="pass", lifecycle=None):
        if lifecycle is None:
            lifecycle = [
                {"operation": "append", "remaining_budget_before": 1000,
                 "remaining_budget_after": 900},
                {"operation": "done", "remaining_budget_before": 900,
                 "remaining_budget_after": 890},
            ]
        return {
            "protocol": mod.PROTOCOL,
            "instance_id": "inst0",
            "mode": mode,
            "task": {"suite": "libero_spatial", "task_id": 1,
                     "seed_index": 0, "init_state_id": 0},
            "action_spec": self.action.as_dict(),
            "camera_spec": self.camera,
            "external_policy": self.manifest,
            "compatibility": {"status": compatibility,
                              "reasons": [] if compatibility == "pass" else ["fixture"]},
            "wall_budget_ms": 1000,
            "max_ticks": 20,
            "max_attempts": 10,
            "rate_hz": 20,
            "lifecycle": lifecycle,
            "ticks": ticks,
        }

    def test_direct_trace_passes_without_opening_score_boundary(self):
        result = mod.validate_trace(self.trace([self.tick(0), self.tick(1)]))
        self.assertEqual(result["status"], "pass")
        self.assertFalse(result["score_eligible"])
        self.assertEqual(result["ticks"], 2)
        self.assertEqual(result["delegated_ticks"], 0)
        self.assertEqual(result["camera_reads"], 2)
        self.assertEqual(result["score_boundary"],
                         {"physical_trials": 0, "model_scores": 0,
                          "official_score_claimed": False})

    def test_hybrid_delegation_and_handback_are_explicit(self):
        ticks = [
            self.tick(0),
            self.tick(1, path="delegated", owner="cerebellum",
                      handoff={"direction": "brain_to_cerebellum",
                               "token": "skill-1", "expected_return": True}),
            self.tick(2, path="delegated", owner="cerebellum"),
            self.tick(3, path="direct", owner="brain",
                      handoff={"direction": "cerebellum_to_brain",
                               "token": "skill-1", "expected_return": True}),
        ]
        result = mod.validate_trace(self.trace(ticks))
        self.assertEqual(result["delegated_ticks"], 2)
        self.assertEqual(result["handoffs"], 1)
        self.assertEqual(result["handbacks"], 1)

    def test_playground_allows_revise_but_exam_does_not(self):
        lifecycle = [
            {"operation": "append", "remaining_budget_before": 1000,
             "remaining_budget_after": 900},
            {"operation": "revise", "remaining_budget_before": 900,
             "remaining_budget_after": 850, "same_seed": True},
            {"operation": "done", "remaining_budget_before": 850,
             "remaining_budget_after": 840},
        ]
        result = mod.validate_trace(self.trace([self.tick(0)], mode="playground",
                                               lifecycle=lifecycle))
        self.assertEqual(result["lifecycle"]["attempts"], 2)
        bad = self.trace([self.tick(0)], mode="exam", lifecycle=lifecycle)
        with self.assertRaises(mod.ConformanceError):
            mod.validate_trace(bad)

    def test_unobserved_fresh_capture_and_clock_undercount_fail(self):
        stale = self.trace([self.tick(0)])
        stale["ticks"][0]["observation"]["camera"]["fresh_capture"] = False
        with self.assertRaises(mod.ConformanceError):
            mod.validate_trace(stale)
        under = self.trace([self.tick(0, undercount=True)])
        with self.assertRaises(mod.ConformanceError):
            mod.validate_trace(under)

    def test_skill_only_actions_are_not_silently_coerced(self):
        bad = self.trace([self.tick(0)])
        bad["ticks"][0]["action"] = {"skill_id": "pick_and_place"}
        with self.assertRaises(mod.ConformanceError):
            mod.validate_trace(bad)

    def test_missing_expected_handback_cannot_finish_done(self):
        bad = self.trace([self.tick(
            0, path="delegated", owner="cerebellum",
            handoff={"direction": "brain_to_cerebellum",
                     "token": "skill-1", "expected_return": True}
        )])
        with self.assertRaises(mod.ConformanceError):
            mod.validate_trace(bad)

    def test_unknown_execution_is_terminal_and_non_retryable(self):
        lifecycle = [{"operation": "unknown_execution", "remaining_budget_before": 1000,
                      "remaining_budget_after": 990}]
        result = mod.validate_trace(self.trace(
            [self.tick(0, status="unknown_execution")], lifecycle=lifecycle))
        self.assertTrue(result["unknown_execution"])
        self.assertFalse(mod.score_free_receipt(result)["score_eligible"])
        continued = self.trace([self.tick(0, status="unknown_execution"), self.tick(1)],
                               lifecycle=lifecycle)
        with self.assertRaises(mod.ConformanceError):
            mod.validate_trace(continued)

    def test_rejected_execution_requires_rejected_terminal_receipt(self):
        lifecycle = [{"operation": "rejected", "remaining_budget_before": 1000,
                      "remaining_budget_after": 990}]
        result = mod.validate_trace(self.trace(
            [self.tick(0, status="rejected")], lifecycle=lifecycle))
        self.assertTrue(result["rejected_execution"])
        bad = self.trace([self.tick(0, status="rejected")])
        with self.assertRaises(mod.ConformanceError):
            mod.validate_trace(bad)

    def test_compatibility_mismatch_is_nc_without_executable_ticks(self):
        lifecycle = [{"operation": "give_up", "remaining_budget_before": 1000,
                      "remaining_budget_after": 999}]
        result = mod.validate_trace(self.trace([], compatibility="NC",
                                               lifecycle=lifecycle))
        self.assertEqual(result["status"], "NC")
        self.assertFalse(result["score_eligible"])
        self.assertEqual(result["score_boundary"]["model_scores"], 0)

    def test_sealed_task_is_rejected_before_execution(self):
        bad = self.trace([self.tick(0)])
        bad["task"]["suite"] = "libero_object"
        bad["task"]["task_id"] = 7
        with self.assertRaises(mod.ConformanceError):
            mod.validate_trace(bad)

    def test_direct_hybrid_pair_requires_same_cell(self):
        common = {
            "task_key": "libero_spatial::1::0",
            "seed_index": 0,
            "init_state_id": 0,
            "observation_schema_sha256": self.manifest["observation_schema_sha256"],
            "action_schema_sha256": self.manifest["action_schema_sha256"],
            "camera_policy_sha256": self.manifest["camera_policy_sha256"],
            "runtime_revision": self.manifest["runtime_revision"],
            "policy_revision": self.manifest["policy_revision"],
            "service_endpoints_sha256": self.manifest["service_endpoints_sha256"],
            "wall_budget_ms": 1000, "max_ticks": 20, "rate_hz": 20,
            "initial_state_sha256": "c" * 64,
        }
        direct = {**common, "control_path": "direct"}
        hybrid = {**common, "control_path": "hybrid"}
        self.assertTrue(mod.compare_direct_hybrid(direct, hybrid)["comparable"])
        changed = {**hybrid, "camera_policy_sha256": "d" * 64}
        self.assertFalse(mod.compare_direct_hybrid(direct, changed)["comparable"])


if __name__ == "__main__":
    unittest.main()
