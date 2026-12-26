from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import condition_registry as registry


class FullProcessConditionRegistryTests(unittest.TestCase):
    def test_covers_all_process_boundaries(self):
        conditions = registry.build_conditions()
        self.assertTrue(registry.validate_conditions(conditions))
        self.assertEqual(len(conditions), 26)
        self.assertEqual({row["boundary"] for row in conditions}, set(registry.BOUNDARIES))

    def test_core_and_extension_counts_are_explicit(self):
        value = registry.build_registry()
        self.assertEqual(value["summary"]["contract_specified_count"], 22)
        self.assertEqual(value["summary"]["extension_planned_count"], 4)
        self.assertEqual(value["summary"]["ood_condition_count"], 1)
        self.assertEqual(value["score_boundary"]["physical_trials"], 0)

    def test_all_nonclean_conditions_are_hidden_and_paired(self):
        for row in registry.build_conditions():
            self.assertTrue(row["paired_clean_required"])
            self.assertTrue(row["condition_hidden_from_policy"])
            self.assertEqual(row["severity_levels"], list(registry.SEVERITIES))
            self.assertEqual(len(row["required_receipts"]), 5)

    def test_ood_requires_extension_status(self):
        row = next(row for row in registry.build_conditions() if row["condition_id"] == "ood_unseen_object")
        self.assertTrue(row["ood"])
        self.assertEqual(row["status"], "extension_planned")
        broken = [dict(item) for item in registry.build_conditions()]
        broken[-3]["status"] = "contract_specified"
        with self.assertRaises(registry.RegistryError):
            registry.validate_conditions(broken)

    def test_mutation_and_digest_fail_closed(self):
        value = registry.build_registry()
        self.assertTrue(registry.validate_registry(value))
        broken = json.loads(json.dumps(value))
        broken["conditions"][0]["condition_hidden_from_policy"] = False
        with self.assertRaises(registry.RegistryError):
            registry.validate_registry(broken, check_digest=False)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "registry.json"
            self.assertEqual(registry.main(["--out", str(out)]), 0)
            written = json.loads(out.read_text(encoding="utf-8"))
            self.assertTrue(registry.validate_registry(written))


if __name__ == "__main__":
    unittest.main()
