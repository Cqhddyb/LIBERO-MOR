import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
from build_language_manifest import TASK_KEYS, build  # noqa: E402


class LanguageManifestTest(unittest.TestCase):
    def test_manifest_is_paired_and_four_suite(self):
        manifest = build()
        self.assertEqual(len(TASK_KEYS), 12)
        self.assertEqual(len(manifest["tasks"]), 12)
        self.assertEqual(len(manifest["entries"]), 12)
        self.assertEqual(manifest["sampling"]["perturbations"], ["paraphrase"])
        self.assertEqual(manifest["sampling"]["severities"], ["easy"])
        self.assertEqual({row["suite"] for row in manifest["entries"]}, {
            "libero_spatial", "libero_object", "libero_goal", "libero_10"
        })
        self.assertTrue(all(row["kind"] == "paraphrase" for row in manifest["entries"]))
        self.assertTrue(all(row["seed_index"] == 0 for row in manifest["entries"]))
        self.assertEqual(len({(row["suite"], row["task_id"], row["init_state_id"]) for row in manifest["entries"]}), 12)

    def test_sealed_object_tasks_are_absent(self):
        manifest = build()
        self.assertFalse(any(
            row["suite"] == "libero_object" and int(row["task_id"]) in {7, 8, 9}
            for row in manifest["entries"]
        ))


if __name__ == "__main__":
    unittest.main()
