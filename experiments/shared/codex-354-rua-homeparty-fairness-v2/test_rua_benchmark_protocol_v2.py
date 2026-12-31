import importlib.util
import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).parent
spec = importlib.util.spec_from_file_location("rua_v2", ROOT / "rua_benchmark_protocol_v2.py")
mod = importlib.util.module_from_spec(spec)
assert spec.loader is not None
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)


class ProtocolV2Tests(unittest.TestCase):
    def setUp(self):
        self.action = mod.ContinuousActionSpec(
            channel_names=("arm_x", "arm_y", "gripper"),
            low=(-1.0, -1.0, 0.0),
            high=(1.0, 1.0, 1.0),
        )
        self.camera = mod.CameraBudgetSpec()
        self.obs_schema = "a" * 64
        self.allowed = ("front_rgb", "wrist_rgb", "proprio")

    def _packet(self, *, instance="i0", tick=0, snapshot="s0",
                frame="f0", available=None, brain_snapshot=None,
                cerebellum_snapshot=None):
        available = list(available or self.allowed)
        return {
            "instance_id": instance,
            "source_stamp": f"{instance}:source:{tick}",
            "tick": tick,
            "snapshot_id": snapshot,
            "observation_schema_sha256": self.obs_schema,
            "available_keys": available,
            "camera": {
                "tick": tick,
                "physical_reads": 1,
                "cache_hits": 1,
                "read_requests": 2,
                "capture_id": f"capture:{tick}",
                "frame_ids": [frame, frame],
                "charged_to_control_clock": True,
            },
            "consumers": {
                "brain": {
                    "instance_id": instance,
                    "source_stamp": f"{instance}:source:{tick}",
                    "tick": tick,
                    "snapshot_id": brain_snapshot or snapshot,
                },
                "cerebellum": {
                    "instance_id": instance,
                    "source_stamp": f"{instance}:source:{tick}",
                    "tick": tick,
                    "snapshot_id": cerebellum_snapshot or snapshot,
                },
            },
        }

    def _manifest(self):
        return mod.ExternalPolicyManifest(
            entrypoint="policy.py",
            policy_class="Policy",
            base_class="BasePolicy",
            runtime_revision="runtime@abc",
            policy_revision="policy@def",
            observation_keys=self.allowed,
            observation_schema_sha256=self.obs_schema,
            action_schema_sha256=self.action.sha256,
            camera_policy_sha256=self.camera.sha256,
            service_endpoints_sha256="b" * 64,
        )

    def test_continuous_full_body_vector_is_required(self):
        self.assertEqual(
            mod.validate_continuous_action([0.2, -0.1, 0.4], self.action),
            (0.2, -0.1, 0.4),
        )
        with self.assertRaises(mod.ProtocolError):
            mod.validate_continuous_action({"skill_id": "grasp"}, self.action)
        with self.assertRaises(mod.ProtocolError):
            mod.validate_continuous_action([0.0, 0.0], self.action)
        with self.assertRaises(mod.ProtocolError):
            mod.validate_continuous_action([0.0, float("nan"), 0.0], self.action)

    def test_camera_cache_hit_is_not_a_second_physical_read(self):
        receipt = mod.validate_camera_ledger(self._packet()["camera"], tick=0,
                                             spec=self.camera)
        self.assertEqual(receipt["physical_reads"], 1)
        self.assertEqual(receipt["cache_hits"], 1)
        bad = dict(self._packet()["camera"])
        bad["physical_reads"] = 2
        with self.assertRaises(mod.ProtocolError):
            mod.validate_camera_ledger(bad, tick=0, spec=self.camera)

    def test_shared_packet_rejects_stale_or_cross_instance_receipts(self):
        ok = mod.validate_shared_observation(
            self._packet(), instance_id="i0", tick=0,
            observation_schema_sha256=self.obs_schema,
            allowed_keys=self.allowed, camera_spec=self.camera,
        )
        self.assertEqual(ok["snapshot_id"], "s0")
        with self.assertRaises(mod.ProtocolError):
            mod.validate_shared_observation(
                self._packet(brain_snapshot="stale"), instance_id="i0", tick=0,
                observation_schema_sha256=self.obs_schema,
                allowed_keys=self.allowed, camera_spec=self.camera,
            )
        with self.assertRaises(mod.ProtocolError):
            mod.validate_shared_observation(
                self._packet(instance="i1"), instance_id="i0", tick=0,
                observation_schema_sha256=self.obs_schema,
                allowed_keys=self.allowed, camera_spec=self.camera,
            )

    def test_multi_instance_trace_keeps_sources_and_snapshots_isolated(self):
        records = [
            {"instance_id": "i0", "source_stamp": "src0:0",
             "snapshot_id": "s0-0", "request_id": "r0", "tick": 0},
            {"instance_id": "i0", "source_stamp": "src0:1",
             "snapshot_id": "s0-1", "request_id": "r1", "tick": 1},
            {"instance_id": "i1", "source_stamp": "src1:0",
             "snapshot_id": "s1-0", "request_id": "r2", "tick": 0},
        ]
        result = mod.validate_instance_trace(records)
        self.assertEqual(result["instance_count"], 2)
        self.assertEqual(result["ticks_by_instance"]["i0"], 2)
        with self.assertRaises(mod.ProtocolError):
            mod.validate_instance_trace(records + [
                {"instance_id": "i1", "source_stamp": "src1:1",
                 "snapshot_id": "s0-1", "request_id": "r3", "tick": 1}
            ])
        with self.assertRaises(mod.ProtocolError):
            mod.validate_instance_trace(records + [
                {"instance_id": "i0", "source_stamp": "src0:3",
                 "snapshot_id": "s0-2", "request_id": "r4", "tick": 3}
            ])

    def test_sealed_task_is_rejected_before_worker_launch(self):
        task = {"suite": "libero_object", "task_id": 7,
                "seed_index": 0, "init_state_id": 0}
        with self.assertRaises(mod.ProtocolError):
            mod.validate_task_binding(task)
        valid = {"suite": "libero_goal", "task_id": 1,
                 "seed_index": 0, "init_state_id": 0}
        self.assertEqual(len(mod.validate_task_binding(valid)), 64)

    def test_observation_allowlist_is_enforced(self):
        with self.assertRaises(mod.ProtocolError):
            mod.validate_shared_observation(
                self._packet(available=["front_rgb", "evaluator_state"]),
                instance_id="i0", tick=0,
                observation_schema_sha256=self.obs_schema,
                allowed_keys=self.allowed, camera_spec=self.camera,
            )

    def test_end_to_end_clock_must_include_all_components(self):
        good = mod.validate_clock_breakdown({
            "acquisition_ms": 4.0, "brain_ms": 8.0,
            "cerebellum_ms": 5.0, "dispatch_ms": 2.0,
            "control_ms": 20.0,
            "clock_basis": "acquisition+brain+cerebellum+dispatch",
        })
        self.assertEqual(good["control_ms"], 20.0)
        with self.assertRaises(mod.ProtocolError):
            mod.validate_clock_breakdown({
                "acquisition_ms": 4.0, "brain_ms": 8.0,
                "cerebellum_ms": 5.0, "dispatch_ms": 2.0,
                "control_ms": 10.0,
                "clock_basis": "acquisition+brain+cerebellum+dispatch",
            })

    def test_aspire_shaped_manifest_pins_policy_and_services(self):
        manifest = self._manifest()
        self.assertEqual(manifest.entrypoint, "policy.py")
        self.assertEqual(len(manifest.sha256), 64)
        with self.assertRaises(mod.ProtocolError):
            mod.ExternalPolicyManifest(
                entrypoint="main.py", policy_class="Policy", base_class="BasePolicy",
                runtime_revision="runtime@abc", policy_revision="policy@def",
                observation_keys=self.allowed, observation_schema_sha256=self.obs_schema,
                action_schema_sha256=self.action.sha256,
                camera_policy_sha256=self.camera.sha256,
                service_endpoints_sha256="b" * 64,
            )

    def test_reset_cannot_restore_budget_and_steps_are_contiguous(self):
        events = [
            {"kind": "reset", "same_seed": True,
             "remaining_budget_before": 100.0, "remaining_budget_after": 98.0},
            {"kind": "step", "tick": 0, "execution_status": "executed",
             "remaining_budget_before": 98.0, "remaining_budget_after": 90.0},
            {"kind": "terminal", "execution_status": "executed",
             "remaining_budget_before": 90.0, "remaining_budget_after": 90.0},
        ]
        result = mod.validate_lifecycle(events, max_ticks=2, wall_budget_ms=100)
        self.assertEqual(result["steps"], 1)
        self.assertFalse(result["unknown_execution"])
        restored = list(events)
        restored[0] = dict(restored[0], remaining_budget_after=101.0)
        with self.assertRaises(mod.ProtocolError):
            mod.validate_lifecycle(restored, max_ticks=2, wall_budget_ms=100)
        gap = list(events)
        gap[1] = dict(gap[1], tick=1)
        with self.assertRaises(mod.ProtocolError):
            mod.validate_lifecycle(gap, max_ticks=2, wall_budget_ms=100)

    def test_unknown_execution_is_terminal_and_not_scoreable(self):
        events = [
            {"kind": "step", "tick": 0, "execution_status": "unknown_execution",
             "remaining_budget_before": 100.0, "remaining_budget_after": 90.0},
            {"kind": "terminal", "execution_status": "unknown_execution",
             "remaining_budget_before": 90.0, "remaining_budget_after": 90.0},
        ]
        lifecycle = mod.validate_lifecycle(events, max_ticks=1, wall_budget_ms=100)
        self.assertTrue(lifecycle["unknown_execution"])
        decision = mod.admit_score(
            trace_valid=True, compatibility_status="pass",
            physical_check_passed=True, cpu_replay_passed=True,
            unknown_execution=True, sealed_holdout_touched=False,
        )
        self.assertFalse(decision["score_eligible"])
        self.assertIsNone(decision["score"])
        self.assertIn("unknown_execution_not_scoreable", decision["reasons"])

    def test_incompatible_adapter_is_NC_not_zero(self):
        receipt = mod.compatibility_receipt(
            action_spec=self.action,
            observed_action_schema_sha256="c" * 64,
            observation_schema_sha256=self.obs_schema,
            expected_observation_schema_sha256=self.obs_schema,
            camera_policy_sha256=self.camera.sha256,
            expected_camera_policy_sha256=self.camera.sha256,
        )
        self.assertEqual(receipt["status"], "NC")
        self.assertIsNone(receipt["score_value"])
        self.assertFalse(receipt["score_eligible"])

    def test_matched_cell_includes_camera_and_runtime_policy(self):
        a = {
            "task_key": "task-a", "observation_schema_sha256": "a",
            "action_schema_sha256": "b", "camera_policy_sha256": "c",
            "runtime_revision": "r1", "wall_budget_ms": 120000,
            "max_ticks": 280, "rate_hz": 20,
        }
        b = dict(a)
        self.assertTrue(mod.compare_cells(a, b)["comparable"])
        b["camera_policy_sha256"] = "different"
        result = mod.compare_cells(a, b)
        self.assertFalse(result["comparable"])
        self.assertIn("camera_policy_sha256_mismatch", result["reasons"])

    def test_score_boundary_stays_zero_for_contract_only_run(self):
        result = mod.admit_score(
            trace_valid=True, compatibility_status="pass",
            physical_check_passed=False, cpu_replay_passed=False,
            unknown_execution=False, sealed_holdout_touched=False,
        )
        self.assertFalse(result["score_eligible"])
        self.assertEqual(result["score_boundary"]["physical_trials"], 0)
        self.assertEqual(result["score_boundary"]["model_scores"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)

