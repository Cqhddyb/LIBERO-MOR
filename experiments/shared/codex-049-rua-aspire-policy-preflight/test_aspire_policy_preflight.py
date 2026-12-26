"""Tests for the score-free ASPIRE policy preflight."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import aspire_policy_preflight as preflight  # noqa: E402


class AspirePolicyPreflightTest(unittest.TestCase):
    def _policy_tree(self, root: Path, *, good_policy: bool = True,
                     same_ports: bool = False) -> str:
        (root / "upstream").mkdir(parents=True)
        (root / "aspire_runtime").mkdir()
        (root / "prompts").mkdir()
        (root / "aspire_runtime" / "runtime.py").write_text(
            "# adapter runtime\n", encoding="utf-8"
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
        if not good_policy:
            policy = "class WrongPolicy: pass\n"
        (root / "policy.py").write_text(policy, encoding="utf-8")
        second_port = 8114 if same_ports else 8115
        (root / "ports.json").write_text(
            json.dumps({"sam3": 8114, "contact_graspnet": second_port}),
            encoding="utf-8",
        )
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

    def test_valid_tree_passes_without_importing_policy(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            revision = self._policy_tree(root)
            receipt = preflight.inspect_policy_root(root, expected_upstream=revision)
            self.assertEqual(receipt["status"], "passed")
            self.assertFalse(receipt["entrypoint"]["imported"])
            self.assertFalse(receipt["entrypoint"]["executed"])
            self.assertEqual(receipt["ports"]["ports"], {"sam3": 8114, "contact_graspnet": 8115})
            self.assertEqual(receipt["score_boundary"]["physical_trials"], 0)
            self.assertTrue(preflight.validate_receipt(receipt))

    def test_upstream_mismatch_fails_closed(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            self._policy_tree(root)
            receipt = preflight.inspect_policy_root(root, expected_upstream="0" * 40)
            self.assertEqual(receipt["status"], "rejected")
            self.assertTrue(any("revision mismatch" in error for error in receipt["errors"]))
            self.assertEqual(receipt["score_boundary"]["model_scores"], 0)

    def test_bad_entrypoint_and_colliding_ports_fail_closed(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            revision = self._policy_tree(root, good_policy=False, same_ports=True)
            receipt = preflight.inspect_policy_root(root, expected_upstream=revision)
            self.assertEqual(receipt["status"], "rejected")
            self.assertTrue(any("does not define class Policy" in error for error in receipt["errors"]))
            self.assertTrue(any("distinct" in error for error in receipt["errors"]))

    def test_cli_writes_a_receipt_and_returns_nonzero_for_rejection(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            self._policy_tree(root, good_policy=False)
            output = root / "preflight.json"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(HERE / "aspire_policy_preflight.py"),
                    "--policy-root", str(root),
                    "--output", str(output),
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 2)
            payload = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(payload["status"], "rejected")
            self.assertTrue(preflight.validate_receipt(payload))


if __name__ == "__main__":
    unittest.main()
