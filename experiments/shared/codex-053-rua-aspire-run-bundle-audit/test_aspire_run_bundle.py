from pathlib import Path
import json
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import aspire_run_bundle as audit


class RunBundleAuditTest(unittest.TestCase):
    def make_bundle(self, root: Path):
        run = root / "run" / "direct" / "supermarket"
        run.mkdir(parents=True)
        policy = root / "policy"
        (policy / "upstream").mkdir(parents=True)
        (policy / "policy.py").write_text("class Policy(BasePolicy):\\n    pass\\n", encoding="utf-8")
        (policy / "ports.json").write_text('{"sam3": 8114, "contact_graspnet": 8115}\n', encoding="utf-8")
        (policy / "upstream" / "REVISION").write_text(
            audit.ASPIRE_UPSTREAM_REVISION + "\n", encoding="utf-8")
        (run / "plan.json").write_text(json.dumps({
            "official_cli": "roborsibench", "run_protocol": "direct",
            "scene": "supermarket", "target": "A1", "eval_success": True,
        }) + "\n", encoding="utf-8")
        (run / "model-usage.json").write_text(json.dumps({
            "by_source": {"gateway": [{"id": "g1"}], "policy": []}
        }) + "\n", encoding="utf-8")
        frozen = policy / "behavior" / "frozen-manifest.sha256"
        frozen.parent.mkdir()
        frozen.write_text("a" * 64 + "  behavior/skill.py\n", encoding="utf-8")
        return run, policy, frozen

    def test_audit_is_score_free_and_reproducible(self):
        with tempfile.TemporaryDirectory() as td:
            run, policy, frozen = self.make_bundle(Path(td))
            receipt = audit.audit_run_bundle(
                run, policy_root=policy, frozen_manifest_path=frozen)
            audit.validate_receipt(receipt, run_root=run, policy_root=policy)
            self.assertFalse(receipt["score_boundary"]["official_score_imported"])
            self.assertEqual(receipt["score_boundary"]["physical_trials"], 0)
            self.assertNotIn("eval_success", receipt["plan"])
            fragment = audit.admission_fragment(receipt)
            self.assertEqual(fragment["bundle_receipt_sha256"], receipt["receipt_sha256"])
            self.assertFalse(fragment["official_score_imported"])

    def test_changed_artifact_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            run, policy, frozen = self.make_bundle(Path(td))
            receipt = audit.audit_run_bundle(
                run, policy_root=policy, frozen_manifest_path=frozen)
            (run / "plan.json").write_text('{"official_cli":"roborsibench"}\n', encoding="utf-8")
            with self.assertRaises(audit.AuditError):
                audit.validate_receipt(receipt, run_root=run, policy_root=policy)

    def test_sealed_task_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            run, policy, frozen = self.make_bundle(Path(td))
            (run / "plan.json").write_text(json.dumps({
                "official_cli": "roborsibench",
                "task": {"suite": "libero_object", "task_id": 7},
            }) + "\n", encoding="utf-8")
            with self.assertRaises(audit.AuditError):
                audit.audit_run_bundle(run, policy_root=policy,
                                       frozen_manifest_path=frozen)

    def test_missing_frozen_manifest_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            run, policy, frozen = self.make_bundle(Path(td))
            frozen.unlink()
            with self.assertRaises(audit.AuditError):
                audit.audit_run_bundle(run, policy_root=policy)


if __name__ == "__main__":
    unittest.main()

