from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aspire_external as a


class AspireExternal(unittest.TestCase):
    def manifest(self, root):
        policy = a.synthetic_policy_root(Path(root) / "policy")
        return a.build_manifest(
            policy,
            adapter_revision="a11e11a",
            requested_keys=["exam/instruction", "exam/frame", "view/front/rgb"],
            available_keys=["exam/instruction", "exam/frame"],
        )

    def test_package_manifest_is_path_independent_and_pinned(self):
        with tempfile.TemporaryDirectory() as name:
            manifest = self.manifest(name)
            self.assertTrue(a.validate_manifest(manifest))
            self.assertNotIn(str(Path(name)), str(manifest))
            self.assertEqual(manifest["upstream_revision"], a.ASPIRE_UPSTREAM_REVISION)

    def test_required_service_and_revision_are_fail_closed(self):
        with tempfile.TemporaryDirectory() as name:
            policy = a.synthetic_policy_root(Path(name) / "policy")
            (policy / "upstream/REVISION").write_text("bad\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                a.build_manifest(policy, adapter_revision="a11e11a",
                                 requested_keys=["exam/instruction"])

    def test_read_permission_is_atomic(self):
        result = a.authorize_read(
            ["exam/instruction", "view/front/rgb"], ["exam/instruction"])
        self.assertEqual(result["code"], "PERMISSION_DENIED")
        self.assertEqual(result["delivered_keys"], [])
        self.assertEqual(result["denied_keys"], ["view/front/rgb"])

    def test_exam_rejects_reset_and_submit(self):
        with self.assertRaises(ValueError):
            a.validate_event({"op": "reset", "generation": 0},
                             phase="exam", available_keys=[])
        with self.assertRaises(ValueError):
            a.validate_event({"op": "submit", "generation": 0},
                             phase="exam", available_keys=[])

    def test_action_receipt_checks_actual_budget_arithmetic(self):
        event = {"op": "action", "frame": 3, "requested_steps": 4,
                 "admitted_steps": 3, "executed_steps": 2, "charged_steps": 2,
                 "budget_before": 10, "budget_after": 8,
                 "status": "partially_executed", "observation_ref": "obs:3"}
        self.assertTrue(a.validate_event(event, phase="exam", available_keys=[]))
        event["budget_after"] = 9
        with self.assertRaises(ValueError):
            a.validate_event(event, phase="exam", available_keys=[])

    def test_documented_auxiliary_api_events_are_audited(self):
        events = [
            {"op": "navigation.map", "frame": 1, "status": "returned",
             "observation_ref": "obs:1"},
            {"op": "robot.get_state", "frame": 1, "status": "returned",
             "observation_ref": "obs:1"},
            {"op": "robot.move_joints", "frame": 1, "requested_steps": 2,
             "admitted_steps": 2, "executed_steps": 2, "charged_steps": 2,
             "budget_before": 10, "budget_after": 8, "status": "executed",
             "observation_ref": "obs:2"},
            {"op": "policy.record", "frame": 2, "kind": "verification",
             "status": "recorded"},
            {"op": "request.status", "frame": 2, "request_id": "req:1",
             "status": "completed", "execution_state": "executed",
             "executed_steps": 2},
        ]
        for event in events:
            self.assertTrue(a.validate_event(event, phase="exam",
                                              available_keys=[]))

    def test_declaration_parameters_and_adapter_source_are_explicit(self):
        self.assertTrue(a.validate_event({
            "op": "done", "seed_mode": "same",
            "include_settled_attempt": False,
            "reason": "verified from public evidence",
            "declaration_source": "agent",
        }, phase="exam", available_keys=[]))
        self.assertTrue(a.validate_event({
            "op": "finish", "generation": 2, "status": "give_up",
            "reason": "adapter timeout", "declaration_source": "adapter",
        }, phase="playground", available_keys=[]))

    def test_model_usage_rejects_double_count_and_wrong_method(self):
        row = lambda call_id, method, source: {
            "call_id": call_id, "method": method, "source": source,
            "prompt_sha256": "a" * 64, "response_sha256": "b" * 64,
            "tokens": 3, "latency_ms": 1.0,
        }
        usage = {"by_source": {
            "gateway": [row("g:1", "api.model.coding", "gateway")],
            "policy": [row("p:1", "api.model.begin", "policy")],
        }}
        self.assertEqual(a.validate_model_usage(usage)["calls"], 2)
        duplicate = {"by_source": {
            "gateway": [row("same", "api.model.call", "gateway")],
            "policy": [row("same", "api.model.begin", "policy")],
        }}
        with self.assertRaises(ValueError):
            a.validate_model_usage(duplicate)

    def test_self_test_is_no_score(self):
        result = a.self_test()
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["physical_trials"], 0)
        self.assertEqual(result["model_scores"], 0)


if __name__ == "__main__":
    unittest.main()
