import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
from build_language_subset import CORE, _load, build_subset, validate_subset  # noqa: E402


class LanguageSubsetTest(unittest.TestCase):
    def test_selector_preserves_source_episode_ids(self):
        manifest = _load(CORE)
        subset = build_subset(manifest)
        validate_subset(subset, manifest)
        self.assertEqual(len(subset["variant_ids"]), 12)
        self.assertEqual(subset["selection"]["expected_rollouts"], 24)
        rows = {str(row["variant_id"]): row for row in manifest["entries"]}
        episodes = [int(rows[vid]["episode"]) for vid in subset["variant_ids"]]
        self.assertNotEqual(episodes, list(range(12)))
        self.assertTrue(subset["selection"]["preserve_source_episode_ids"])

    def test_four_suites_and_no_sealed_tasks(self):
        manifest = _load(CORE)
        subset = build_subset(manifest)
        rows = {str(row["variant_id"]): row for row in manifest["entries"]}
        self.assertEqual({rows[vid]["suite"] for vid in subset["variant_ids"]}, {
            "libero_spatial", "libero_object", "libero_goal", "libero_10"
        })
        self.assertFalse(any(
            rows[vid]["suite"] == "libero_object" and int(rows[vid]["task_id"]) in {7, 8, 9}
            for vid in subset["variant_ids"]
        ))


if __name__ == "__main__":
    unittest.main()
