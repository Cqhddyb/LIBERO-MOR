from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import multisuite_registry as registry


class MultisuiteRegistryTests(unittest.TestCase):
    def test_default_registry_covers_four_evidence_states(self):
        value = registry.build_registry()
        self.assertEqual(value["summary"]["registered_suite_count"], 4)
        self.assertEqual(value["summary"]["registered_task_count"], 102)
        self.assertEqual(value["summary"]["score_eligible_task_count"], 20)
        self.assertTrue(registry.validate_registry(value))

    def test_non_core_rows_are_not_score_eligible(self):
        value = registry.build_registry()
        for suite in value["suites"]:
            if suite["suite_id"] != "libero_core":
                self.assertTrue(all(row["score_eligible"] is False for row in suite["task_rows"]))

    def test_robotwin_blocked_task_is_preserved(self):
        value = registry.build_registry()
        suite = next(row for row in value["suites"] if row["suite_id"] == "robotwin_diverse_10")
        self.assertEqual(suite["initialized_task_count"], 9)
        self.assertEqual(suite["blocked_tasks"], ["put_bottles_dustbin"])
        self.assertEqual(suite["status"], "partial_scene_observation_subset")

    def test_aspire_protocol_plan_is_not_a_physical_result(self):
        value = registry.build_registry()
        suite = next(row for row in value["suites"] if row["suite_id"] == "roborsibench_aspire")
        self.assertEqual(suite["status"], "protocol_planned_bundle_blocked")
        self.assertEqual(suite["task_count"], 30)
        self.assertEqual(suite["planned_row_count"], 150)
        self.assertEqual(suite["planned_exam_counts"], {"direct": 60, "transfer": 30, "zero-shot": 60})
        self.assertFalse(suite["evidence"]["real_policy_bundle_present"])
        self.assertEqual(suite["pilot_conditions"], ["clean", "vision_occlusion"])

    def test_source_hashes_are_present_and_score_boundary_is_zero(self):
        value = registry.build_registry()
        self.assertFalse(value["score_boundary"]["official_score_imported"])
        self.assertEqual(value["score_boundary"]["physical_trials"], 0)
        for suite in value["suites"]:
            self.assertTrue(suite["source_artifacts"])
            for source in suite["source_artifacts"]:
                self.assertEqual(len(source["sha256"]), 64)

    def test_digest_and_cli_output_are_valid(self):
        value = registry.build_registry()
        self.assertEqual(value["registry_sha256"], registry.digest({k: v for k, v in value.items() if k != "registry_sha256"}))
        with tempfile.TemporaryDirectory() as name:
            out = Path(name) / "registry.json"
            self.assertEqual(registry.main(["--out", str(out)]), 0)
            written = json.loads(out.read_text(encoding="utf-8"))
            self.assertTrue(registry.validate_registry(written))

    def test_sealed_object_task_is_rejected(self):
        value = registry.build_registry()
        bad = json.loads(json.dumps(value))
        core = next(row for row in bad["suites"] if row["suite_id"] == "libero_core")
        core["task_rows"].append({"task_id": "libero_object:task_7", "suite": "libero_object", "score_eligible": True})
        core["task_count"] += 1
        with self.assertRaises(registry.RegistryError):
            registry.validate_registry(bad, check_digest=False)


if __name__ == "__main__":
    unittest.main()
