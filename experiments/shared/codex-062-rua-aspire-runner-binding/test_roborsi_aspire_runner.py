from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("runner", HERE / "roborsi_aspire_runner.py")
assert spec and spec.loader
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


def write_preflight(path: Path, policy_root: Path) -> None:
    body = {
        "protocol": runner.preflight.PROTOCOL,
        "adapter_revision": runner.preflight.ADAPTER_REVISION,
        "documentation": runner.preflight.DOC_URL,
        "policy_root": str(policy_root),
        "official_upstream": {"repository": "NVlabs/ASPIRE", "expected_commit": runner.preflight.OFFICIAL_UPSTREAM_COMMIT, "observed_commit": runner.preflight.OFFICIAL_UPSTREAM_COMMIT, "match": True, "error": None},
        "layout": {},
        "entrypoint": {},
        "ports": {},
        "manifest": {},
        "service_health": {"required": True, "health_check_performed": False, "status": "not_run", "note": "manual"},
        "score_boundary": dict(runner.preflight.SCORE_BOUNDARY),
        "sealed_holdout_touched": False,
        "status": "passed",
        "errors": [],
        "warnings": [],
    }
    body["receipt_sha256"] = runner.preflight.digest({k: v for k, v in body.items() if k != "receipt_sha256"})
    path.write_text(json.dumps(body), encoding="utf-8")


class RunnerBindingTests(unittest.TestCase):
    def test_dry_run_builds_documented_command_sequence(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            policy = root / "policy"
            policy.mkdir()
            launcher = root / "launcher.sh"
            launcher.write_text("#!/bin/sh\n", encoding="utf-8")
            receipt = root / "preflight.json"
            write_preflight(receipt, policy)
            plan = runner.build_launch_plan(
                policy_root=policy,
                runtime_launcher=launcher,
                output_root=root / "runs",
                protocol="direct",
                scene="supermarket",
                target="A1",
                preflight_receipt=receipt,
                executable="definitely-not-installed-roborsibench",
            )
            self.assertEqual(plan["status"], "dry_run")
            self.assertEqual(plan["launch_status"], "awaiting_runner")
            self.assertEqual([cmd[1] for cmd in plan["commands"].values()], ["plan", "run", "inspect"])
            self.assertFalse(plan["admission"]["physical_trial_created"])
            runner.validate_launch_plan(plan)

    def test_plan_is_ready_only_after_matching_preflight(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            policy = root / "policy"
            policy.mkdir()
            launcher = root / "launcher.sh"
            launcher.write_text("#!/bin/sh\n", encoding="utf-8")
            receipt = root / "preflight.json"
            write_preflight(receipt, policy)
            plan = runner.build_launch_plan(
                policy_root=policy,
                runtime_launcher=launcher,
                output_root=root / "runs",
                protocol="transfer",
                scene="supermarket",
                target="B1",
                preflight_receipt=receipt,
                executable=str(launcher),
            )
            self.assertEqual(plan["launch_status"], "ready")
            self.assertEqual(plan["preflight"]["status"], "passed")

    def test_missing_preflight_and_unsafe_token_fail_closed(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            policy = root / "policy"
            policy.mkdir()
            launcher = root / "launcher.sh"
            launcher.write_text("#!/bin/sh\n", encoding="utf-8")
            plan = runner.build_launch_plan(
                policy_root=policy,
                runtime_launcher=launcher,
                output_root=root / "runs",
                protocol="direct",
                scene="supermarket",
                target="A1",
            )
            self.assertEqual(plan["launch_status"], "awaiting_preflight")
            with self.assertRaises(runner.RunnerBindingError):
                runner.build_launch_plan(
                    policy_root=policy,
                    runtime_launcher=launcher,
                    output_root=root / "runs",
                    protocol="direct",
                    scene="bad/scene",
                    target="A1",
                )

    def test_output_cannot_be_nested_under_policy(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            policy = root / "policy"
            policy.mkdir()
            launcher = root / "launcher.sh"
            launcher.write_text("#!/bin/sh\n", encoding="utf-8")
            with self.assertRaises(runner.RunnerBindingError):
                runner.build_launch_plan(
                    policy_root=policy,
                    runtime_launcher=launcher,
                    output_root=policy / "runs",
                    protocol="direct",
                    scene="supermarket",
                    target="A1",
                )


if __name__ == "__main__":
    unittest.main()
