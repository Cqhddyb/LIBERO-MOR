from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import task_inventory as inv


class RobotTwinInventoryTest(unittest.TestCase):
    def setUp(self):
        self.path = HERE / "manifest_robotwin2_task_inventory_v1.json"
        self.manifest = inv.load_and_validate(self.path)

    def test_is_exactly_fifty_score_free_tasks(self):
        self.assertEqual(len(self.manifest["tasks"]), 50)
        self.assertFalse(self.manifest["policy"]["scores_eligible"])
        self.assertFalse(self.manifest["policy"]["native_vla_leaderboard"])
        self.assertTrue(all(task["score_status"] == "not_run" for task in self.manifest["tasks"]))

    def test_core_candidate_is_balanced_but_not_admitted(self):
        core = [task for task in self.manifest["tasks"] if task["candidate_tier"] == "core_extension_candidate"]
        self.assertEqual(len(core), 12)
        self.assertTrue(all(task["adapter_status"] == "not_implemented" for task in core))
        self.assertIn("handover", {task["probe_family"] for task in core})
        self.assertIn("stacking", {task["probe_family"] for task in core})
        self.assertIn("tool_use", {task["probe_family"] for task in core})

    def test_libero_sealed_holdout_remains_false(self):
        self.assertEqual(self.manifest["sealed_holdout"]["task_ids"], [7, 8, 9])
        self.assertFalse(self.manifest["sealed_holdout"]["touched"])

    def test_digest_and_task_ids_are_stable(self):
        self.assertEqual(
            self.manifest["source"]["official_page_sha256"],
            inv.OFFICIAL_PAGE_SHA256,
        )
        ids = [task["task_id"] for task in self.manifest["tasks"]]
        self.assertEqual(len(ids), len(set(ids)))


if __name__ == "__main__":
    unittest.main()
