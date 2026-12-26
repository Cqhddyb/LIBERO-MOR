from pathlib import Path
import json
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_subset as subset


class CurrentManifestSubsetTest(unittest.TestCase):
    def test_checked_in_subset_matches_current_manifest(self):
        manifest, digest = subset.load_manifest()
        value = json.loads((HERE / "subset.json").read_text(encoding="utf-8"))
        subset.validate_subset(value, manifest, digest)
        self.assertEqual(value["status"], "planned")
        self.assertEqual(value["selection"]["expected_rollouts"], 6)
        self.assertEqual(len(value["variant_ids"]), 5)

    def test_rebuild_is_byte_stable(self):
        manifest, digest = subset.load_manifest()
        expected = subset.build_subset(manifest, digest)
        checked = json.loads((HERE / "subset.json").read_text(encoding="utf-8"))
        self.assertEqual(expected, checked)

    def test_changed_manifest_hash_is_rejected(self):
        manifest, digest = subset.load_manifest()
        value = json.loads((HERE / "subset.json").read_text(encoding="utf-8"))
        with self.assertRaises(ValueError):
            subset.validate_subset(value, manifest, "0" * 64)

    def test_sealed_task_is_rejected(self):
        manifest, digest = subset.load_manifest()
        value = json.loads((HERE / "subset.json").read_text(encoding="utf-8"))
        altered = dict(manifest)
        altered["entries"] = [dict(row) for row in manifest["entries"]]
        selected_id = value["variant_ids"][0]
        for row in altered["entries"]:
            if row["variant_id"] == selected_id:
                row["suite"] = "libero_object"
                row["task_id"] = 7
                break
        with self.assertRaises(ValueError):
            subset.validate_subset(value, altered, digest)


if __name__ == "__main__":
    unittest.main()
