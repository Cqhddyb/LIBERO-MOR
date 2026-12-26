from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import robotwin_adapter as a


class RobotTwinAdapterTest(unittest.TestCase):
    def plan(self):
        return a.build_run_plan(
            robotwin_root="/opt/RoboTwin",
            task_slug="lift_pot",
            task_config="demo_clean",
            policy_name="test-policy",
            port=8801,
            protocol="ws",
            device_id=0,
            test_num=2,
            seed=100000,
            source_revision="11702113eb0ef07d57222e2de88770d020b925c5",
            xpolicylab_revision="e17e8b0934d193374a1aa16d90c9f0c64ca46d2e",
            source_preflight={"assets_ready": False},
        )

    def test_checked_in_source_preflight_receipt_is_valid(self):
        receipt = a.json.loads((HERE / "preflight_robotwin_official_h20_3_20261226.json").read_text())
        self.assertTrue(a.validate_source_preflight_receipt(receipt))
    def test_official_command_and_score_boundary(self):
        plan = self.plan()
        self.assertTrue(a.validate_run_plan(plan))
        command = plan["commands"]["official_eval"]
        self.assertIn("--task_name", command)
        self.assertIn("lift_pot", command)
        self.assertFalse(plan["score_boundary"]["official_eval_success_imported"])

    def test_receipt_requires_independent_evidence(self):
        receipt = {
            "episode_id": "lift_pot-100000",
            "task_slug": "lift_pot",
            "task_config": "demo_clean",
            "seed": 100000,
            "official_eval_success": True,
            "official_step_count": 42,
            "action_contract": {"type": "qpos", "dimension": 14, "finite": True, "bounded": True},
            "trace_sha256": "a" * 64,
            "checker_sha256": "b" * 64,
            "replay_sha256": "c" * 64,
            "diagnostic_card_episode": {"status": "scored", "strict": True},
            "official_score_imported": False,
        }
        self.assertTrue(a.validate_episode_receipt(receipt))

    def test_official_success_cannot_become_imported_score(self):
        receipt = {
            "episode_id": "lift_pot-100000", "task_slug": "lift_pot", "task_config": "demo_clean",
            "seed": 100000, "official_eval_success": True, "official_step_count": 42,
            "action_contract": {"type": "qpos", "dimension": 14, "finite": True, "bounded": True},
            "trace_sha256": "a" * 64, "checker_sha256": "b" * 64, "replay_sha256": "c" * 64,
            "diagnostic_card_episode": {}, "official_score_imported": True,
        }
        with self.assertRaises(ValueError):
            a.validate_episode_receipt(receipt)

    def test_unsupported_task_config_rejected(self):
        with self.assertRaises(ValueError):
            plan = self.plan()
            plan["task_config"] = "demo_random"
            a.validate_run_plan(plan)


if __name__ == "__main__":
    unittest.main()

