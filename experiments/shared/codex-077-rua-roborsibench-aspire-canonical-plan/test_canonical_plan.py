from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import canonical_task_manifest as manifest
import batch_command_builder as commands


class CanonicalManifestTests(unittest.TestCase):
    def test_catalog_is_three_scenes_and_thirty_tasks(self):
        tasks = manifest.build_task_catalog()
        self.assertEqual(len(tasks), 30)
        self.assertEqual({row["scene"] for row in tasks}, set(manifest.SCENES))
        self.assertEqual(manifest.validate_task_catalog(tasks), True)

    def test_protocol_scope_matches_documented_30_30_15_with_two_seeds(self):
        value = manifest.build_registry()
        scope = value["scope"]
        self.assertEqual(scope["task_counts"], {"zero-shot": 30, "direct": 30, "transfer": 15})
        self.assertEqual(scope["planned_exam_counts"], {"zero-shot": 60, "direct": 60, "transfer": 30})
        self.assertEqual(scope["planned_exam_count_total"], 150)
        self.assertTrue(manifest.validate_registry(value))

    def test_transfer_edges_are_scene_local_and_exact(self):
        for row in manifest.build_task_catalog():
            for parent in row["depends_on"]:
                self.assertIn(parent, manifest.TARGETS)
                self.assertNotEqual(parent, row["target"])
            self.assertEqual(row["transfer_eligible"], row["target"] in manifest.TRANSFER_TARGETS)

    def test_registry_is_score_free_and_bundle_blocked(self):
        value = manifest.build_registry()
        self.assertFalse(value["score_boundary"]["official_score_imported"])
        self.assertEqual(value["physical_trials"], 0)
        self.assertEqual(value["model_scores"], 0)
        self.assertFalse(value["real_policy_bundle_present"])
        self.assertEqual(value["status"], "protocol_planned_bundle_blocked")

    def test_digest_and_cli_output(self):
        value = manifest.build_registry()
        self.assertEqual(value["registry_sha256"], manifest.digest({k: v for k, v in value.items() if k != "registry_sha256"}))
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "manifest.json"
            self.assertEqual(manifest.main(["--out", str(out)]), 0)
            written = json.loads(out.read_text(encoding="utf-8"))
            self.assertTrue(manifest.validate_registry(written))

    def test_bad_task_graph_is_rejected(self):
        tasks = manifest.build_task_catalog()
        tasks[5]["depends_on"] = ["A1"]
        with self.assertRaises(manifest.CanonicalPlanError):
            manifest.validate_task_catalog(tasks)


class BatchCommandTests(unittest.TestCase):
    def test_batch_covers_all_nine_protocol_scene_groups(self):
        receipt = commands.build_batch_receipt(
            policy_root=Path("/bundle/policy/aspire"),
            runtime_launcher=Path("/repo/script/launch/roboevolve-python.sh"),
            output_root=Path("/runs/codex-077"),
        )
        self.assertEqual(receipt["group_count"], 9)
        self.assertTrue(commands.validate_batch_receipt(receipt))
        pairs = {(row["protocol"], row["scene"]) for row in receipt["groups"]}
        self.assertEqual(len(pairs), 9)

    def test_commands_are_shell_free_and_score_free(self):
        row = commands.build_group_commands(
            binary="roborsibench", protocol="transfer", scene="lab",
            policy_root=Path("/bundle/policy/aspire"),
            runtime_launcher=Path("/repo/script/launch/roboevolve-python.sh"),
            output_root=Path("/runs/codex-077"),
        )
        self.assertEqual(row["plan"][:4], ["roborsibench", "plan", "--protocol", "transfer"])
        self.assertIn("--include-task-graph", row["plan"])
        self.assertIn("--policy", row["run"])
        self.assertNotIn(";", " ".join(row["run"]))
        self.assertEqual(row["score_boundary"]["physical_trials"], 0)

    def test_unsafe_path_is_rejected(self):
        with self.assertRaises(commands.CommandPlanError):
            commands.build_group_commands(
                binary="roborsibench", protocol="zero-shot", scene="lab",
                policy_root=Path("bad\npath"),
                runtime_launcher=Path("/repo/launcher"),
                output_root=Path("/runs"),
            )

    def test_digest_and_cli_output(self):
        receipt = commands.build_batch_receipt(
            policy_root=Path("/bundle/policy/aspire"),
            runtime_launcher=Path("/repo/script/launch/roboevolve-python.sh"),
            output_root=Path("/runs/codex-077"),
        )
        self.assertEqual(receipt["receipt_sha256"], commands.digest({k: v for k, v in receipt.items() if k != "receipt_sha256"}))
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "commands.json"
            self.assertEqual(commands.main([
                "--policy-root", "/bundle/policy/aspire",
                "--runtime-launcher", "/repo/script/launch/roboevolve-python.sh",
                "--output-root", "/runs/codex-077",
                "--out", str(out),
            ]), 0)
            written = json.loads(out.read_text(encoding="utf-8"))
            self.assertTrue(commands.validate_batch_receipt(written))


if __name__ == "__main__":
    unittest.main()
