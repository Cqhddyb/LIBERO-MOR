from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aspire_lifecycle_matrix as m


class AspireLifecycleMatrixTest(unittest.TestCase):
    def test_compiles_playground_direct_and_transfer_exam_rows(self):
        matrix = m.compile_matrix(
            scene="supermarket",
            target="A1",
            seeds=[0, 1],
            conditions=["clean", "motion_blur"],
        )
        self.assertEqual(matrix["row_count"], 12)
        playground = [row for row in matrix["rows"] if row["phase"] == "playground"]
        direct = [row for row in matrix["rows"] if row["protocol"] == "direct" and row["phase"] == "exam"]
        transfer = [row for row in matrix["rows"] if row["protocol"] == "transfer"]
        self.assertTrue(playground)
        self.assertTrue(all(not row["score_eligible"] for row in playground))
        self.assertTrue(all("independent_vla_diag_checker" in row["requires"] for row in direct))
        self.assertTrue(all("source_exam_dependency" in row["requires"] for row in transfer))
        self.assertTrue(all(row["skill_write_allowed"] is False for row in direct + transfer))
        self.assertFalse(matrix["sealed_holdout_touched"])

    def test_validation_rejects_score_eligible_playground(self):
        matrix = m.compile_matrix(
            scene="supermarket", target="A1", seeds=[0], conditions=["clean"],
            include_direct_exam=False, include_transfer_exam=False,
        )
        matrix["rows"][0]["score_eligible"] = True
        with self.assertRaises(m.MatrixError):
            m.validate_matrix(matrix)

    def test_validation_rejects_transfer_without_source_dependency(self):
        matrix = m.compile_matrix(
            scene="supermarket", target="A1", seeds=[0], conditions=["clean"],
            include_playground=False, include_direct_exam=False,
        )
        matrix["rows"][0]["requires"].remove("source_exam_dependency")
        with self.assertRaises(m.MatrixError):
            m.validate_matrix(matrix)

    def test_receipt_is_score_free_and_deterministic(self):
        a = m.compile_matrix(scene="supermarket", target="A1", seeds=[0], conditions=["clean"])
        b = m.compile_matrix(scene="supermarket", target="A1", seeds=[0], conditions=["clean"])
        self.assertEqual(m.build_receipt(a), m.build_receipt(b))
        receipt = m.build_receipt(a)
        self.assertEqual(receipt["status"], "compiled")
        self.assertEqual(receipt["physical_trials"], 0)
        self.assertEqual(receipt["model_scores"], 0)
        self.assertFalse(receipt["score_boundary"]["official_score_imported"])


if __name__ == "__main__":
    unittest.main()
