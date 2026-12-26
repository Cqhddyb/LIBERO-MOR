from __future__ import annotations

import copy
from pathlib import Path
import tempfile
import unittest
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import tri_protocol_admission as admission


class TriProtocolAdmissionTests(unittest.TestCase):
    def test_default_matrix_is_score_free_and_has_all_three_protocols(self):
        matrix = admission.compile_matrix()
        self.assertEqual(matrix["protocols"], ["zero-shot", "direct", "transfer"])
        self.assertEqual(matrix["row_count"], 18)
        self.assertEqual(matrix["protocol_counts"], {"zero-shot": 4, "direct": 6, "transfer": 8})
        self.assertEqual(matrix["phase_counts"], {"playground": 6, "exam": 12})
        self.assertEqual(matrix["physical_trials"], 0)
        self.assertFalse(matrix["official_score_imported"])
        self.assertTrue(admission.validate_matrix(matrix))

    def test_perturbations_are_hidden_and_paired_with_same_protocol_clean(self):
        matrix = admission.compile_matrix(conditions=("clean", "language_paraphrase"), seeds=(0,))
        exam = [row for row in matrix["rows"] if row["phase"] == "exam"]
        self.assertEqual(len(exam), 6)
        by_id = {row["run_id"]: row for row in exam}
        for row in exam:
            if row["condition"] == "language_paraphrase":
                self.assertTrue(row["condition_hidden"])
                clean = by_id[row["paired_clean_id"]]
                self.assertEqual(clean["condition"], "clean")
                self.assertEqual(clean["protocol"], row["protocol"])
                self.assertEqual(clean["task_id"], row["task_id"])
                self.assertEqual(clean["seed"], row["seed"])

    def test_zero_shot_has_no_practice_source_and_starts_at_baseline(self):
        matrix = admission.compile_matrix(conditions=("clean",), seeds=(0,))
        rows = [row for row in matrix["rows"] if row["protocol"] == "zero-shot"]
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["phase"], "exam")
        self.assertEqual(row["input_version"], "baseline")
        self.assertEqual(row["source_playground_ids"], [])
        self.assertFalse(row["reset_allowed"])
        self.assertFalse(row["skill_write_allowed"])

    def test_direct_and_transfer_sources_are_explicit(self):
        matrix = admission.compile_matrix(conditions=("clean",), seeds=(0,))
        rows = [row for row in matrix["rows"] if row["phase"] == "exam"]
        by_id = {row["run_id"]: row for row in matrix["rows"]}
        direct = next(row for row in rows if row["protocol"] == "direct")
        self.assertEqual(len(direct["source_playground_ids"]), 1)
        self.assertEqual(by_id[direct["source_playground_ids"][0]]["protocol"], "direct")
        transfer = next(row for row in rows if row["protocol"] == "transfer")
        self.assertEqual(len(transfer["source_playground_ids"]), 2)
        self.assertEqual(transfer["depends_on"], ["A1", "A2"])
        self.assertTrue(all(by_id[src]["protocol"] == "transfer" for src in transfer["source_playground_ids"]))

    def test_missing_clean_pair_is_rejected(self):
        matrix = admission.compile_matrix(conditions=("clean", "vision_occlusion"), seeds=(0,))
        broken = copy.deepcopy(matrix)
        broken["rows"] = [
            row for row in broken["rows"]
            if not (row["protocol"] == "zero-shot" and row["condition"] == "clean")
        ]
        broken["row_count"] = len(broken["rows"])
        broken["protocol_counts"]["zero-shot"] -= 1
        broken["phase_counts"]["exam"] -= 1
        with self.assertRaises(admission.AdmissionError):
            admission.validate_matrix(broken, check_digest=False)

    def test_sealed_libero_object_task_is_rejected(self):
        with self.assertRaises(admission.AdmissionError):
            admission.compile_matrix(tasks=[{
                "suite": "libero_object",
                "task_id": "libero_object:7",
                "scene": "libero_object",
                "target": "7",
                "depends_on": ["6"],
            }], seeds=(0,), conditions=("clean",))

    def test_digest_is_deterministic_and_cli_writes_valid_json(self):
        first = admission.compile_matrix(seeds=(0,), conditions=("clean",))
        second = admission.compile_matrix(seeds=(0,), conditions=("clean",))
        self.assertEqual(first["matrix_sha256"], second["matrix_sha256"])
        with tempfile.TemporaryDirectory() as name:
            out = Path(name) / "matrix.json"
            self.assertEqual(admission.main(["--seeds", "0", "--conditions", "clean", "--out", str(out)]), 0)
            written = admission.json.loads(out.read_text(encoding="utf-8"))
            self.assertTrue(admission.validate_matrix(written))


if __name__ == "__main__":
    unittest.main()
