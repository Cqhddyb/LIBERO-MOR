import importlib.util
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("codex074_audit", HERE / "audit_scene_smoke.py")
module = importlib.util.module_from_spec(spec)
assert spec.loader is not None
sys.modules[spec.name] = module
spec.loader.exec_module(module)


class Codex074AuditTest(unittest.TestCase):
    def test_remote_receipt_is_nine_pass_one_fail_and_score_free(self):
        rows = module._load(HERE / "remote_smoke_receipt.json")
        audit = module.build_audit(
            rows,
            source_log_sha256="07450c8122c04f8cd8560e15e175baef7e2a07a9fb97c18e47ba11f109838b74",
            source_manifest_sha256="cd383b166222000dc40ad096771c1a7aeb91b4e3f9db4c7b09a8096d99d4aa4e",
        )
        self.assertEqual(audit["status"], "partial_scene_observation_subset")
        self.assertEqual(audit["coverage"]["initialized_tasks"], 9)
        self.assertEqual(audit["coverage"]["failed_tasks"], 1)
        self.assertEqual(audit["failures"][0]["task"], "put_bottles_dustbin")
        self.assertFalse(audit["evidence"]["official_policy_success_imported"])
        self.assertEqual(audit["score_boundary"]["policy_trials"], 0)
        self.assertFalse(audit["sealed_holdout_touched"])
        module.validate_audit(audit)

    def test_unknown_or_missing_task_cannot_be_admitted(self):
        rows = module._load(HERE / "remote_smoke_receipt.json")
        rows[0]["task"] = "unknown_task"
        with self.assertRaises(module.AuditError):
            module.validate_rows(rows)

    def test_pass_rows_require_all_three_views_and_14_dof(self):
        rows = module._load(HERE / "remote_smoke_receipt.json")
        rows[1]["frames"].pop("right_camera")
        with self.assertRaises(module.AuditError):
            module.validate_rows(rows)


if __name__ == "__main__":
    unittest.main()
