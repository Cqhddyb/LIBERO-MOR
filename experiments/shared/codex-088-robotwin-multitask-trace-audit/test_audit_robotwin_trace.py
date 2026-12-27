from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import audit_robotwin_trace as audit  # noqa: E402


class RobotTwinTraceAuditTests(unittest.TestCase):
    def test_audit_is_trace_only_and_covers_four_tasks_three_seeds(self):
        value = audit.audit(HERE / "evidence")
        self.assertTrue(audit.validate_audit(value))
        self.assertEqual(value["coverage"]["task_count"], 4)
        self.assertEqual(value["coverage"]["episode_count"], 12)
        self.assertEqual(value["coverage"]["seeds"], [51, 52, 53])
        self.assertFalse(value["gates"]["score_eligible"])
        self.assertEqual(value["score_boundary"]["physical_trials"], 0)
        self.assertFalse(value["score_boundary"]["official_score_imported"])

    def test_official_success_is_not_promoted_and_ood_is_not_claimed(self):
        value = audit.audit(HERE / "evidence")
        self.assertTrue(value["official_evidence"]["official_success_is_not_a_vla_diag_score"])
        self.assertFalse(value["coverage"]["ood_unseen_object_claim_admitted"])
        self.assertFalse(value["coverage"]["object_exposure_ledger_present"])
        self.assertFalse(value["gates"]["cpu_no_render_replay_verified"])

    def test_digest_detects_mutation(self):
        value = audit.audit(HERE / "evidence")
        value["timing"]["max_inference_p95_ms"] += 1.0
        with self.assertRaises(audit.AuditError):
            audit.validate_audit(value)


if __name__ == "__main__":
    unittest.main()
