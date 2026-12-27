import importlib.util
from pathlib import Path
import tempfile
import unittest
import sys

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("roborsibench_aspire_cli", HERE / "roborsibench_aspire_cli.py")
module = importlib.util.module_from_spec(spec)
assert spec.loader is not None
sys.modules[spec.name] = module
spec.loader.exec_module(module)


class RoboRsiAspireCliAdapterTest(unittest.TestCase):
    def _spec(self, root: Path, **kwargs):
        defaults = dict(
            protocol="direct",
            scene="supermarket",
            target="A1",
            policy_root=root / "policy",
            output_root=root / "runs" / "a1",
        )
        defaults.update(kwargs)
        defaults["policy_root"].mkdir(parents=True, exist_ok=True)
        return module.RunSpec(**defaults)

    def test_documented_plan_run_inspect_commands_are_shell_free(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            spec = self._spec(root, runtime_launcher=root / "launch.sh")
            spec.runtime_launcher.write_text("#!/bin/sh\n", encoding="utf-8")
            plan = module.build_plan_command(spec)
            run = module.build_run_command(spec)
            inspect = module.build_inspect_command(spec)
            self.assertEqual(plan[:2], ["roborsibench", "plan"])
            self.assertIn("--protocol", plan)
            self.assertEqual(run[:2], ["roborsibench", "run"])
            self.assertIn("--policy", run)
            self.assertIn("--runtime-launcher", run)
            self.assertEqual(inspect[:2], ["roborsibench", "inspect"])
            for command in (plan, run, inspect):
                self.assertIsInstance(command, list)
                self.assertNotIn(";", " ".join(command))

    def test_zero_shot_is_a_documented_shell_free_protocol(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            spec = self._spec(root, protocol="zero-shot")
            plan = module.build_plan_command(spec)
            run = module.build_run_command(spec)
            inspect = module.build_inspect_command(spec)
            self.assertIn("zero-shot", plan)
            self.assertIn("zero-shot", run)
            self.assertEqual(inspect[:2], ["roborsibench", "inspect"])

    def test_sealed_libero_object_tasks_are_rejected_before_cli(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            spec = self._spec(root, task_suite="libero_object", task_id=8)
            with self.assertRaises(module.CliAdapterError):
                module.validate_spec(spec)

    def test_dry_run_is_score_free_and_does_not_need_preflight(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            spec = self._spec(root)
            receipt = module.run_adapter(spec, dry_run=True)
            self.assertEqual(receipt["status"], "planned_only")
            self.assertFalse(receipt["score_boundary"]["official_score_imported"])
            self.assertEqual(receipt["score_boundary"]["physical_trials"], 0)
            self.assertFalse(receipt["execution"]["started"])
            module.validate_receipt(receipt)

    def test_real_run_is_blocked_without_verified_preflight(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            spec = self._spec(root)
            receipt = module.run_adapter(spec, dry_run=False)
            self.assertEqual(receipt["status"], "blocked_preflight")
            self.assertFalse(receipt["execution"]["started"])
            self.assertFalse(receipt["score_boundary"]["official_score_imported"])

    def test_artifact_inventory_hashes_without_importing_official_score(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            output = root / "runs" / "direct" / "supermarket"
            output.mkdir(parents=True)
            # Deliberately include score-like fields. The adapter must not parse
            # or copy them into its receipt.
            (output / "plan.json").write_text(
                '{"protocol":"direct","success":true,"score":0.99}\n',
                encoding="utf-8",
            )
            (output / "model-usage.json").write_text(
                '{"by_source":{"gateway":[],"policy":[]}}\n',
                encoding="utf-8",
            )
            (output / "frozen-manifest.sha256").write_text(
                "sha256  skills/grasp.py\n", encoding="utf-8",
            )
            (output / "run.json").write_text(
                '{"declaration":"done","events":[]}\n', encoding="utf-8",
            )
            inventory = module.inventory_artifacts(root / "runs")
            self.assertTrue(inventory["ready_for_evidence_gate"])
            self.assertFalse(inventory["score_fields_parsed"])
            receipt_text = str(inventory)
            self.assertNotIn("0.99", receipt_text)
            self.assertNotIn("success", receipt_text)


    def test_documented_report_json_is_inventory_evidence_only(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            output = root / "runs" / "direct" / "supermarket"
            output.mkdir(parents=True)
            (output / "plan.json").write_text("{\"success\":true}\n", encoding="utf-8")
            (output / "report.json").write_text(
                "{\"exam_scoring\":{\"success\":true,\"score\":1.0}}\n",
                encoding="utf-8",
            )
            inventory = module.inventory_artifacts(root / "runs")
            self.assertEqual(inventory["artifacts"]["report"]["status"], "found")
            self.assertTrue(inventory["ready_for_evidence_gate"])
            self.assertFalse(inventory["score_fields_parsed"])
            self.assertNotIn("1.0", str(inventory))
            self.assertNotIn("success", str(inventory))

    def test_ambiguous_artifacts_fail_closed(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root / "a").mkdir()
            (root / "b").mkdir()
            for directory in (root / "a", root / "b"):
                (directory / "plan.json").write_text("{}\n", encoding="utf-8")
                (directory / "model-usage.json").write_text("{}\n", encoding="utf-8")
            inventory = module.inventory_artifacts(root)
            self.assertFalse(inventory["ready_for_evidence_gate"])
            self.assertEqual(inventory["artifacts"]["plan"]["status"], "ambiguous")


if __name__ == "__main__":
    unittest.main()
