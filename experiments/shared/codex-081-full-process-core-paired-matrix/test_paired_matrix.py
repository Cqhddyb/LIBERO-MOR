from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import paired_matrix as matrix


class FullProcessCorePairedMatrixTests(unittest.TestCase):
    def test_frozen_core_becomes_560_rows_with_100_clean_pairs(self):
        value = matrix.build_matrix()
        self.assertTrue(matrix.validate_matrix(value))
        self.assertEqual(value["row_count"], 560)
        self.assertEqual(value["clean_row_count"], 100)
        self.assertEqual(value["perturbed_row_count"], 460)
        self.assertEqual(value["pair_group_count"], 100)

    def test_every_probe_has_expected_count_and_clean_pair(self):
        value = matrix.build_matrix()
        self.assertEqual(value["probe_counts"], {
            "s0": 100,
            "C1_spatial": 55,
            "C1C2_swapped_B": 25,
            "C2_rebind": 80,
            "C3a_displacement": 40,
            "C3b_grasp_slip": 40,
            "C4a_exo_bg_ctrl": 40,
            "C4a_exo_target_occl": 40,
            "C4b_wrist_blackout": 40,
            "C4c_proprio_offset": 40,
            "C5a_transient_occl": 35,
            "C5b_subgoal_interrupt": 25,
        })
        by_id = {row["episode_id"]: row for row in value["rows"]}
        for row in value["rows"]:
            clean = by_id[row["paired_clean_id"]]
            self.assertEqual(clean["probe"], "s0")
            self.assertEqual(clean["pair_group_id"], row["pair_group_id"])
            self.assertEqual(clean["init_index"], row["init_index"])

    def test_matrix_is_score_free_and_sealed_tasks_are_absent(self):
        value = matrix.build_matrix()
        self.assertFalse(value["score_boundary"]["official_score_imported"])
        self.assertEqual(value["score_boundary"]["physical_trials"], 0)
        for row in value["rows"]:
            self.assertFalse(row["score_eligible"])
            self.assertNotIn(f"libero_object:{row['task_uid']}", {"libero_object:7", "libero_object:8", "libero_object:9"})

    def test_mutation_and_cli_digest_fail_closed(self):
        value = matrix.build_matrix()
        broken = json.loads(json.dumps(value))
        broken["rows"][1]["paired_clean_id"] = broken["rows"][2]["episode_id"]
        with self.assertRaises(matrix.MatrixError):
            matrix.validate_matrix(broken, check_digest=False)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "matrix.json"
            self.assertEqual(matrix.main(["--out", str(out)]), 0)
            written = json.loads(out.read_text(encoding="utf-8"))
            self.assertTrue(matrix.validate_matrix(written))


if __name__ == "__main__":
    unittest.main()
