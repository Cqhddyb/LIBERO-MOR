import json
from pathlib import Path
import tempfile
import unittest

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import aspire_surface as surface


def policy_tree(root):
    for relative in surface.REQUIRED_DIRS:
        (root / relative).mkdir()
    (root / "policy.py").write_text("class Policy(BasePolicy):\n    pass\n", encoding="utf-8")
    (root / "ports.json").write_text('{"sam3":8114,"contact_graspnet":8115}', encoding="utf-8")
    (root / "prompts/main-agent-prompt.md").write_text("main\n", encoding="utf-8")
    (root / "prompts/subagent-prompt.md").write_text("worker\n", encoding="utf-8")
    (root / "upstream/REVISION").write_text("fa00f0e\n", encoding="utf-8")


class AspireSurface(unittest.TestCase):
    def test_manifest_requires_runtime_tree_and_records_available_keys(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            policy_tree(root)
            manifest = surface.build_manifest(
                root, upstream_revision="fa00f0e", adapter_revision="fb72245",
                requested_keys=["exam/instruction", "view/front/rgb"],
                available_keys=["exam/instruction"],
            )
            self.assertTrue(surface.validate_manifest(manifest))
            self.assertEqual(manifest["observation"]["policy_available_keys"], ["exam/instruction"])
            self.assertNotIn(str(root), json.dumps(manifest))

    def test_manifest_rejects_missing_aspire_runtime(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            policy_tree(root)
            (root / "aspire_runtime").rmdir()
            with self.assertRaises(ValueError):
                surface.build_manifest(root, upstream_revision="fa00f0e",
                                       adapter_revision="fb72245",
                                       requested_keys=["exam/instruction"])

    def test_phase_operation_boundary_matches_exam_restrictions(self):
        append = {"op": "append", "segment": "x", "actions": [
            {"kind": "look", "target": "front", "steps": 1}]}
        self.assertTrue(surface.validate_operation(append, "exam"))
        with self.assertRaises(ValueError):
            surface.validate_operation({"op": "revise", "segment": "x", "actions": [
                {"kind": "look", "target": "front", "steps": 1}]}, "exam")
        with self.assertRaises(ValueError):
            surface.validate_operation({"op": "read_skill", "skill": "x"}, "exam")
        self.assertTrue(surface.validate_operation({"op": "repeat"}, "playground"))

    def test_usage_requires_method_source_alignment_and_unique_ids(self):
        row = lambda call_id, method, source: {
            "call_id": call_id, "method": method, "source": source,
            "prompt_sha256": "a" * 64, "response_sha256": "b" * 64,
            "tokens": 3, "latency_ms": 1.0,
        }
        usage = {"by_source": {
            "gateway": [row("g:1", "api.model.open", "gateway")],
            "policy": [row("p:1", "api.model.request", "policy")],
        }}
        self.assertEqual(surface.validate_usage(usage)["calls"], 2)
        with self.assertRaises(ValueError):
            surface.validate_usage({"by_source": {
                "gateway": [row("same", "api.model.open", "gateway")],
                "policy": [row("same", "api.model.request", "policy")],
            }})
        with self.assertRaises(ValueError):
            surface.validate_usage({"by_source": {
                "gateway": [row("g:2", "api.model.request", "gateway")],
            }})

    def test_exam_trace_rejects_coordinator_reset_and_revision(self):
        skills = surface.FrozenSkills({"skill-a": "look first"})
        skills.freeze()
        skills.read("skill-a", phase="exam", frame=1)
        usage = {"by_source": {}}
        trace = {
            "protocol": surface.PROTOCOL, "phase": "exam", "events": [],
            "lifecycle": {"coordinator_calls": 0, "reset_calls": 0, "skill_writes": 0,
                           "revision_replays": 0, "submitted": True},
            "skill_audit": skills.audit(), "model_usage": usage,
            "declaration": "done", "independent_check": {"passed": True},
            "autonomous_success": True,
        }
        self.assertTrue(surface.validate_trace(trace))
        trace["lifecycle"]["reset_calls"] = 1
        with self.assertRaises(ValueError):
            surface.validate_trace(trace)

    def test_success_still_requires_independent_check(self):
        result = surface.self_test()
        self.assertEqual(result["status"], "passed")
        self.assertFalse(result["official_compatibility"])
        self.assertEqual(result["physical_trials"], 0)
        self.assertEqual(result["model_scores"], 0)


if __name__ == "__main__":
    unittest.main()
