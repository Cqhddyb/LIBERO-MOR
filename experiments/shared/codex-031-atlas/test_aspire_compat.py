import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aspire_compat as c


def policy_tree(root):
    (root / "prompts").mkdir()
    (root / "upstream").mkdir()
    (root / "policy.py").write_text("class Policy(BasePolicy):\n    pass\n", encoding="utf-8")
    (root / "ports.json").write_text('{"sam3":8114,"contact_graspnet":8115}', encoding="utf-8")
    (root / "prompts/main-agent-prompt.md").write_text("main\n", encoding="utf-8")
    (root / "prompts/subagent-prompt.md").write_text("worker\n", encoding="utf-8")
    (root / "upstream/REVISION").write_text("fa00f0e\n", encoding="utf-8")


class AspireCompat(unittest.TestCase):
    def test_manifest_is_path_independent_and_content_bound(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            policy_tree(root)
            keys = ["exam/instruction", "view/front/rgb"]
            a = c.build_manifest(root, upstream_revision="fa00f0e", adapter_revision="fb72245",
                                 observation_keys=keys)
            b = c.build_manifest(root, upstream_revision="fa00f0e", adapter_revision="fb72245",
                                 observation_keys=keys)
            self.assertEqual(a, b)
            self.assertNotIn(str(root), json.dumps(a))
            self.assertTrue(c.validate_manifest(a))

    def test_manifest_rejects_missing_entry_and_unauthorized_key(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            policy_tree(root)
            (root / "policy.py").write_text("class Policy(BasePolicy):\n    pass\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                c.build_manifest(root, upstream_revision="fa00f0e", adapter_revision="fb72245",
                                 observation_keys=["sim/hidden_state"])
            (root / "policy.py").unlink()
            with self.assertRaises(ValueError):
                c.build_manifest(root, upstream_revision="fa00f0e", adapter_revision="fb72245",
                                 observation_keys=["exam/instruction"])

    def test_frozen_skills_record_reads_and_reject_mutation(self):
        skills = c.FrozenSkills({"skill-a": "look before pick"})
        manifest = skills.freeze()
        text, event = skills.read("skill-a", phase="exam", frame=12)
        self.assertEqual(text, "look before pick")
        self.assertEqual(event["sha256"], manifest["skills"][0]["sha256"])
        with self.assertRaises(ValueError):
            skills.replace("skill-a", "changed")
        self.assertEqual(skills.audit()["read_skills"], 1)

    def test_usage_separates_gateway_and_policy_calls(self):
        row = lambda call_id, source: {
            "call_id": call_id, "source": source, "prompt_sha256": "a" * 64,
            "response_sha256": "b" * 64, "tokens": 3, "latency_ms": 1.0}
        usage = {"by_source": {"gateway": [row("g:1", "gateway")],
                               "policy": [row("p:1", "policy")]}}
        result = c.validate_usage(usage)
        self.assertEqual(result["calls"], 2)
        duplicate = {"by_source": {"gateway": [row("same", "gateway")],
                                   "policy": [row("same", "policy")]}}
        with self.assertRaises(ValueError):
            c.validate_usage(duplicate)

    def test_action_boundary_rejects_code_and_accepts_declaration(self):
        adapted = c.adapt_operation({"op": "done"}, "exam")
        self.assertEqual(adapted["operation"], "done")
        with self.assertRaises(ValueError):
            c.adapt_operation({"op": "done", "code": "open('/tmp/x')"}, "exam")
        with self.assertRaises(ValueError):
            c.adapt_operation({"op": "append", "segment": "x", "actions": [],
                               "python": "print(1)"}, "playground")

    def test_self_test_is_no_score(self):
        result = c.self_test()
        self.assertEqual(result["status"], "passed")
        self.assertFalse(result["official_compatibility"])
        self.assertEqual(result["physical_trials"], 0)
        self.assertEqual(result["model_scores"], 0)


if __name__ == "__main__":
    unittest.main()
