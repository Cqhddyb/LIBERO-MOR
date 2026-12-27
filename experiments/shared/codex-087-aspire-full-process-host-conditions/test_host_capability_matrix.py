from __future__ import annotations

import sys
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_host_capability_matrix as matrix  # noqa: E402


class HostCapabilityMatrixTests(unittest.TestCase):
    def test_matrix_is_26_row_score_free_and_hash_bound(self):
        value = matrix.build_matrix()
        self.assertTrue(matrix.validate_matrix(value))
        self.assertEqual(value["summary"]["condition_count"], 27)
        self.assertEqual(value["summary"]["perturbation_condition_count"], 26)
        self.assertEqual(value["summary"]["host_executable_unit_tested"], 15)
        self.assertEqual(value["summary"]["renderer_or_world_blocked"], 12)
        self.assertEqual(value["summary"]["bridge_registered_count"], 15)
        self.assertEqual(value["summary"]["host_executable_count"], 15)
        self.assertEqual(value["score_boundary"]["physical_trials"], 0)
        self.assertFalse(value["score_boundary"]["official_score_imported"])

    def test_world_and_ood_conditions_remain_blocked(self):
        value = matrix.build_matrix()
        rows = {row["condition_id"]: row for row in value["conditions"]}
        for condition_id in ("world_environment_intervention", "ood_unseen_object", "vision_camera_shake"):
            self.assertEqual(rows[condition_id]["host_status"], "blocked_until_renderer_or_world_hook")
        for condition_id in ("world_environment_intervention", "ood_unseen_object", "vision_camera_shake"):
            self.assertFalse(rows[condition_id]["bridge_registered"])
            self.assertFalse(rows[condition_id]["host_executable"])


if __name__ == "__main__":
    unittest.main()
