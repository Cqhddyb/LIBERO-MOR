import json
import tempfile
import unittest
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from build_manifest import build  # noqa: E402


class LanguageManifestTest(unittest.TestCase):
    def test_manifest_is_deterministic_and_excludes_sealed_tasks(self):
        first = build()
        second = build()
        self.assertEqual(first["manifest_sha256"], second["manifest_sha256"])
        self.assertEqual(first["statistics"]["source_tasks"], 20)
        self.assertEqual(first["statistics"]["variants"], 100)
        self.assertFalse(any(item.get("suite") == "libero_object" and item.get("task_id") in {7, 8, 9} for item in first["tasks"]))
        self.assertEqual(first["score_eligible"], False)

    def test_semantic_contract_and_unique_ids(self):
        manifest = build()
        ids = [item["variant_id"] for item in manifest["tasks"]]
        self.assertEqual(len(ids), len(set(ids)))
        for item in manifest["tasks"]:
            contract = item["semantic_contract"]
            self.assertIn("target_identity", contract)
            self.assertIn("destination_identity", contract)
            self.assertIn("spatial_relation", contract)
            self.assertEqual(item["score_status"], "not_run")


if __name__ == "__main__":
    unittest.main()
