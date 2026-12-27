from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import roborsibench_aspire_docs_conformance as conformance  # noqa: E402


class AspireDocsConformanceTests(unittest.TestCase):
    def _bundle(self, root: Path, *, include_services: bool = True,
                same_ports: bool = False) -> str:
        (root / "upstream").mkdir(parents=True)
        (root / "aspire_runtime").mkdir()
        (root / "prompts").mkdir()
        if include_services:
            (root / "services").mkdir()
        (root / "aspire_runtime" / "runtime.py").write_text(
            "# runtime\n", encoding="utf-8"
        )
        (root / "prompts" / "main-agent-prompt.md").write_text(
            "# prompt\n", encoding="utf-8"
        )
        policy = (
            "from plugin.RoboRSIBench.policy.base_policy import BasePolicy\n\n"
            "class Policy(BasePolicy):\n"
            "    async def interact(self):\n"
            "        return None\n"
        )
        (root / "policy.py").write_text(policy, encoding="utf-8")
        second_port = 8114 if same_ports else 8115
        (root / "ports.json").write_text(
            json.dumps({"sam3": 8114, "contact_graspnet": second_port}),
            encoding="utf-8",
        )
        if include_services:
            for name in ("bootstrap.sh", "start.sh", "check.py"):
                (root / "services" / name).write_text("# service\n", encoding="utf-8")
        subprocess.run(["git", "init", "-q", str(root / "upstream")], check=True)
        subprocess.run(
            ["git", "-C", str(root / "upstream"), "config", "user.name", "test"],
            check=True,
        )
        subprocess.run(
            ["git", "-C", str(root / "upstream"), "config", "user.email", "test@example.com"],
            check=True,
        )
        (root / "upstream" / "README").write_text("pinned\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(root / "upstream"), "add", "README"], check=True)
        subprocess.run(
            ["git", "-C", str(root / "upstream"), "commit", "-q", "-m", "pin"],
            check=True,
        )
        return subprocess.check_output(
            ["git", "-C", str(root / "upstream"), "rev-parse", "HEAD"],
            text=True,
        ).strip()

    def test_documented_bundle_passes_without_import_or_execution(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            revision = self._bundle(root)
            receipt = conformance.inspect_bundle(root, expected_upstream=revision)
            self.assertEqual(receipt["status"], "passed")
            self.assertTrue(receipt["layout"]["services"]["exists"])
            self.assertTrue(receipt["ports"]["shared_by_policy_and_services"])
            self.assertTrue(receipt["service_boundary"]["evaluator_starts_services"] is False)
            self.assertEqual(receipt["score_boundary"]["physical_trials"], 0)
            self.assertTrue(conformance.validate_receipt(receipt))

    def test_missing_service_tree_fails_closed(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            revision = self._bundle(root, include_services=False)
            receipt = conformance.inspect_bundle(root, expected_upstream=revision)
            self.assertEqual(receipt["status"], "rejected")
            self.assertTrue(any("services" in error for error in receipt["errors"]))
            self.assertFalse(receipt["score_boundary"]["official_score_imported"])

    def test_colliding_ports_fail_closed(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            revision = self._bundle(root, same_ports=True)
            receipt = conformance.inspect_bundle(root, expected_upstream=revision)
            self.assertEqual(receipt["status"], "rejected")
            self.assertTrue(any("distinct" in error for error in receipt["errors"]))

    def test_lifecycle_commands_match_documented_frontend_and_keep_output_outside_policy(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            revision = self._bundle(root)
            receipt = conformance.inspect_bundle(root, expected_upstream=revision)
            self.assertEqual(receipt["status"], "passed")
            output = root.parent / "aspire-b1-run"
            commands = conformance.build_lifecycle_commands(
                protocol="transfer", phase="exam", scene="supermarket", target="B1",
                policy_root=root, output_root=output,
            )
            self.assertEqual(commands["plan"][:2], ["roborsibench", "plan"])
            self.assertIn("--protocol", commands["plan"])
            self.assertIn("--policy", commands["run"])
            self.assertEqual(commands["inspect"][:2], ["roborsibench", "inspect"])
            self.assertTrue(str(root) not in commands["inspect"][-1])
            self.assertEqual(commands["phase"], ["exam"])

    def test_cli_writes_hashed_receipt_and_rejects_missing_bundle(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name) / "missing"
            output = Path(name) / "receipt.json"
            proc = subprocess.run(
                [
                    sys.executable, str(HERE / "roborsibench_aspire_docs_conformance.py"),
                    "--policy-root", str(root), "--output", str(output),
                ],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(proc.returncode, 2)
            payload = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(payload["status"], "rejected")
            self.assertTrue(conformance.validate_receipt(payload))
            self.assertEqual(payload["score_boundary"]["model_scores"], 0)


if __name__ == "__main__":
    unittest.main()
