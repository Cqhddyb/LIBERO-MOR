from pathlib import Path
import json
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import aspire_run as runner

EXTERNAL = HERE.parent / "codex-033-rua-aspire"
sys.path.insert(0, str(EXTERNAL))
import aspire_external as external


def make_fixture(root):
    policy = external.synthetic_policy_root(Path(root) / "policy")
    manifest = external.build_manifest(
        policy,
        adapter_revision="a11a11a",
        requested_keys=["exam/instruction", "exam/frame"],
        available_keys=["exam/instruction", "exam/frame"],
    )
    plan = runner.build_run_plan(
        policy,
        scene="supermarket",
        target="A1",
        output_root=Path(root) / "runs",
        runtime_launcher=Path(root) / "launch.py",
    )
    trace = {
        "protocol": external.PROTOCOL,
        "manifest_sha256": manifest["manifest_sha256"],
        "phase": "exam",
        "seed": 23,
        "available_keys": ["exam/instruction", "exam/frame"],
        "events": [
            {"op": "read", "frame": 0,
             "requested_keys": ["exam/instruction"],
             "delivered_keys": ["exam/instruction"], "denied_keys": [],
             "observation_ref": "obs:0"},
            {"op": "action", "frame": 0, "requested_steps": 4,
             "admitted_steps": 4, "executed_steps": 4, "charged_steps": 4,
             "budget_before": 20, "budget_after": 16, "status": "executed",
             "observation_ref": "obs:1"},
            {"op": "done", "declaration_source": "agent"},
        ],
        "declaration": "done",
        "independent_check": {"passed": True},
        "autonomous_success": True,
        "model_usage": {"by_source": {"gateway": [], "policy": []}},
        "timing": {"wall_ms": 125.0, "simulation_steps": 4,
                   "inference_wait_ms": 32.0},
        "physical_trials": 0,
        "model_scores": 0,
        "official_score_claimed": False,
    }
    health = {
        "passed": True,
        "services": {
            name: {"port": manifest["surface_manifest"]["services"][name],
                   "healthy": True, "evidence_sha256": "a" * 64}
            for name in external.REQUIRED_SERVICES
        },
    }
    ipc = {"protocol": "atlas-rua-external-worker-ipc-v1", "passed": True,
           "receipt_sha256": "b" * 64}
    task = {"suite": "libero_spatial", "task_id": 0, "seed": 23,
            "sealed_holdout_touched": False}
    physical = {
        "strict": True,
        "strict20_defined": True,
        "strict20": True,
        "relaxed": True,
        "other_run3": False,
        "intervention_delivered": True,
        "recovered": True,
        "strict_after_recovery": True,
        "replay_sha256": "c" * 64,
    }
    receipt = runner.build_pilot_receipt(
        manifest=manifest, run_plan=plan, trace=trace, task=task,
        ipc=ipc, service_health=health, physical=physical,
    )
    return policy, manifest, plan, trace, receipt


class AspireRunTest(unittest.TestCase):
    def test_contract_is_score_free(self):
        value = runner.contract()
        self.assertFalse(value["score_boundary"]["native_vla_leaderboard"])
        self.assertEqual(value["score_boundary"]["package_gate_trials"], 0)
        self.assertIn("manual_service_health_receipt_passed",
                      value["admission_requirements"])

    def test_checked_in_contract_receipt_matches_code(self):
        path = HERE / "contract.json"
        self.assertTrue(path.is_file())
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), runner.contract())

    def test_documented_run_plan_is_canonical_and_outside_policy(self):
        with tempfile.TemporaryDirectory() as name:
            policy = external.synthetic_policy_root(Path(name) / "policy")
            plan = runner.build_run_plan(
                policy, scene="supermarket", target="A1",
                output_root=Path(name) / "runs",
                runtime_launcher=Path(name) / "launch.py",
            )
            self.assertTrue(runner.validate_run_plan(plan))
            self.assertEqual(plan["commands"]["plan"][:2], ["roborsibench", "plan"])
            self.assertEqual(plan["commands"]["run"][:2], ["roborsibench", "run"])
            self.assertEqual(plan["commands"]["inspect"][:2], ["roborsibench", "inspect"])
            self.assertIn("/direct/supermarket", plan["run_output"].replace("\\", "/"))
            with self.assertRaises(ValueError):
                runner.build_run_plan(
                    policy, scene="supermarket", target="A1",
                    output_root=policy / "runs",
                    runtime_launcher=Path(name) / "launch.py",
                )

    def test_pilot_receipt_and_card_are_separate_from_native_vla(self):
        with tempfile.TemporaryDirectory() as name:
            _, manifest, plan, _, receipt = make_fixture(name)
            self.assertTrue(runner.validate_pilot_receipt(
                receipt, manifest=manifest, run_plan=plan))
            card = runner.build_diagnostic_card(receipt)
            self.assertEqual(card["physical"]["strict"], {"n": 1, "d": 1, "rate": 1.0})
            self.assertEqual(card["physical"]["strict20"], {"n": 1, "d": 1, "rate": 1.0})
            self.assertTrue(card["not_native_vla"])
            self.assertFalse(card["score_boundary"]["native_vla_leaderboard"])

    def test_sealed_task_is_rejected_before_pilot_admission(self):
        with tempfile.TemporaryDirectory() as name:
            _, manifest, plan, trace, receipt = make_fixture(name)
            task = dict(receipt["task"], suite="libero_object", task_id=7)
            with self.assertRaises(ValueError):
                runner.build_pilot_receipt(
                    manifest=manifest, run_plan=plan, trace=trace, task=task,
                    ipc=receipt["external_ipc"],
                    service_health=receipt["service_health"],
                    physical=receipt["physical"],
                )

    def test_service_failure_and_non_agent_declaration_are_rejected(self):
        with tempfile.TemporaryDirectory() as name:
            _, manifest, plan, trace, receipt = make_fixture(name)
            health = {
                "passed": False,
                "services": {
                    key: dict(value)
                    for key, value in receipt["service_health"]["services"].items()
                },
            }
            health["services"]["sam3"]["healthy"] = False
            with self.assertRaises(ValueError):
                runner.build_pilot_receipt(
                    manifest=manifest, run_plan=plan, trace=trace,
                    task=receipt["task"], ipc=receipt["external_ipc"],
                    service_health=health, physical=receipt["physical"],
                )

            non_agent = dict(trace)
            non_agent["events"] = list(trace["events"][:-1]) + [
                {"op": "done", "declaration_source": "adapter"}
            ]
            with self.assertRaises(ValueError):
                runner.build_pilot_receipt(
                    manifest=manifest, run_plan=plan, trace=non_agent,
                    task=receipt["task"], ipc=receipt["external_ipc"],
                    service_health=receipt["service_health"],
                    physical=receipt["physical"],
                )

            malformed = dict(receipt)
            malformed["service_health"] = {"passed": True, "services": {}}
            with self.assertRaises(ValueError):
                runner.validate_pilot_receipt(malformed)


if __name__ == "__main__":
    unittest.main()
