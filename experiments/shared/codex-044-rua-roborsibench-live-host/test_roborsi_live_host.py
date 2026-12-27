from pathlib import Path
import json
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import roborsi_live_host as live

ROOT = HERE.parent / "codex-033-rua-aspire"
sys.path.insert(0, str(ROOT))
import aspire_external as external


TASK = {
    "suite": "libero_spatial",
    "task_id": 0,
    "seed_index": 0,
    "init_state_id": 0,
    "sealed_holdout_touched": False,
}
KEYS = ("exam/instruction", "exam/frame", "view/front/rgb")


def _provider(frame, keys):
    values = {
        "exam/instruction": "pick the red block and place it in the bowl",
        "exam/frame": frame,
        "view/front/rgb": {"format": "png", "frame": frame},
    }
    return {key: values[key] for key in keys}


def _executor(payload, admitted):
    assert payload["action_type"] == "joint_delta"
    return {"executed_steps": admitted, "simulation_steps": admitted}


class LiveHostTest(unittest.TestCase):
    def test_contract_is_score_free(self):
        contract = live.contract()
        self.assertFalse(contract["score_boundary"]["native_vla_leaderboard"])
        self.assertEqual(contract["score_boundary"]["physical_trials"], 0)
        self.assertIn("real_worker_ipc", contract["physical_admission"])

    def test_exam_worker_produces_valid_receipt_and_request_status(self):
        with tempfile.TemporaryDirectory() as name:
            policy = external.synthetic_policy_root(Path(name) / "policy")

            def worker(host):
                obs = host.read(KEYS)
                self.assertEqual(obs["exam/frame"], 0)
                action = host.action({"action_type": "joint_delta", "values": [0.0]},
                                     steps=2)
                self.assertEqual(action["executed_steps"], 2)
                status = host.request_status(action["request_id"])
                self.assertEqual(status["execution_state"], "executed")
                host.done(reason="goal verified", declaration_source="agent")

            receipt = live.build_live_host_receipt(
                policy_root=policy, task=TASK, phase="exam", seed=17,
                available_keys=KEYS, step_budget=4,
                observation_provider=_provider, action_executor=_executor,
                worker=worker, independent_check_passed=True,
            )
            self.assertTrue(live.validate_receipt(receipt))
            self.assertTrue(receipt["trace"]["autonomous_success"])
            self.assertEqual(receipt["score_boundary"]["model_scores"], 0)
            self.assertEqual(len(receipt["request_receipts"]), 1)

    def test_atomic_read_permission_failure_is_recorded(self):
        with tempfile.TemporaryDirectory() as name:
            policy = external.synthetic_policy_root(Path(name) / "policy")

            def worker(host):
                with self.assertRaises(ValueError):
                    host.read(["exam/instruction", "view/wrist/rgb"])
                host.give_up(reason="permission denied", declaration_source="agent")

            receipt = live.build_live_host_receipt(
                policy_root=policy, task=TASK, phase="exam", seed=18,
                available_keys=KEYS, step_budget=1,
                observation_provider=_provider, action_executor=_executor,
                worker=worker, independent_check_passed=False,
            )
            events = receipt["trace"]["events"]
            self.assertEqual(events[0]["op"], "read")
            self.assertEqual(events[0]["delivered_keys"], [])
            self.assertEqual(events[0]["denied_keys"], ["view/wrist/rgb"])

    def test_exam_rejects_reset_and_adapter_declaration_is_not_autonomous(self):
        with tempfile.TemporaryDirectory() as name:
            policy = external.synthetic_policy_root(Path(name) / "policy")

            def worker(host):
                with self.assertRaises(ValueError):
                    host.reset()
                host.done(declaration_source="adapter")

            receipt = live.build_live_host_receipt(
                policy_root=policy, task=TASK, phase="exam", seed=19,
                available_keys=KEYS, step_budget=1,
                observation_provider=_provider, action_executor=_executor,
                worker=worker, independent_check_passed=True,
            )
            self.assertFalse(receipt["trace"]["autonomous_success"])
            self.assertEqual(receipt["trace"]["events"][-1]["declaration_source"],
                             "adapter")

    def test_playground_reset_keeps_session_budget_and_sim_clock(self):
        with tempfile.TemporaryDirectory() as name:
            policy = external.synthetic_policy_root(Path(name) / "policy")
            manifest = external.build_manifest(policy, adapter_revision=live.ADAPTER_REVISION,
                requested_keys=KEYS, available_keys=KEYS, policy_id="fixture")
            cfg = live.HostConfig(phase="playground", seed=0, task=TASK, available_keys=KEYS,
                                  step_budget=3, manifest_sha256=manifest["manifest_sha256"])
            host = live.LiveHost(cfg, observation_provider=_provider, action_executor=_executor)
            command = {"action_type":"joint_delta"}
            host.action(command, steps=2)
            host.reset()
            self.assertEqual(host.remaining_steps, 1)
            self.assertEqual(host.action(command, steps=3)["executed_steps"], 1)
            host.reset()
            self.assertEqual(host.action(command)["executed_steps"], 0)
            host.give_up()
            trace = host.build_trace(independent_check_passed=False)
            self.assertEqual(trace["timing"]["simulation_steps"], 3)
            self.assertTrue(external.validate_trace(trace, manifest=manifest))
            # Internally consistent individual event, but an invalid session refund.
            trace["events"][2].update(budget_before=3, budget_after=2)
            with self.assertRaisesRegex(ValueError, "budget increased"):
                external.validate_trace(trace, manifest=manifest)

    def test_model_usage_rolls_back_and_wait_is_recorded(self):
        with tempfile.TemporaryDirectory() as name:
            policy = external.synthetic_policy_root(Path(name) / "policy")

            def worker(host):
                host.add_inference_wait(12.5)
                with self.assertRaises(ValueError):
                    host.record_model_usage({"source": "policy", "call_id": "dup"})
                host.give_up(declaration_source="agent")

            receipt = live.build_live_host_receipt(
                policy_root=policy, task=TASK, phase="exam", seed=21,
                available_keys=KEYS, step_budget=1,
                observation_provider=_provider, action_executor=_executor,
                worker=worker, independent_check_passed=False,
            )
            self.assertEqual(receipt["trace"]["model_usage"],
                             {"by_source": {"gateway": [], "policy": []}})
            self.assertEqual(receipt["trace"]["timing"]["inference_wait_ms"],
                             12.5)

    def test_step_budget_and_sealed_task_fail_closed(self):
        with tempfile.TemporaryDirectory() as name:
            policy = external.synthetic_policy_root(Path(name) / "policy")

            def worker(host):
                first = host.action({"action_type": "joint_delta"}, steps=3)
                self.assertEqual(first["executed_steps"], 1)
                self.assertEqual(first["execution_state"], "partially_executed")
                host.give_up(declaration_source="agent")

            receipt = live.build_live_host_receipt(
                policy_root=policy, task=TASK, phase="exam", seed=20,
                available_keys=KEYS, step_budget=1,
                observation_provider=_provider, action_executor=_executor,
                worker=worker, independent_check_passed=False,
            )
            action = receipt["trace"]["events"][0]
            self.assertEqual(action["budget_after"], 0)
            sealed = dict(TASK, suite="libero_object", task_id=7)
            with self.assertRaises(ValueError):
                live.build_live_host_receipt(
                    policy_root=policy, task=sealed, phase="exam", seed=20,
                    available_keys=KEYS, step_budget=1,
                    observation_provider=_provider, action_executor=_executor,
                    worker=worker, independent_check_passed=False,
                )


if __name__ == "__main__":
    unittest.main()
