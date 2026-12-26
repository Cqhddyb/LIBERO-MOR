from pathlib import Path
import copy
import importlib.util
import json
import unittest

HERE = Path(__file__).resolve().parent
INV_DIR = HERE.parent / "codex-070-rua-rsi-transfer-admission"
inv_spec = importlib.util.spec_from_file_location("task_inventory", INV_DIR / "task_inventory.py")
inv = importlib.util.module_from_spec(inv_spec)
assert inv_spec.loader is not None
inv_spec.loader.exec_module(inv)
mod_spec = importlib.util.spec_from_file_location("rsi_firstwave_matrix", HERE / "rsi_firstwave_matrix.py")
mod = importlib.util.module_from_spec(mod_spec)
assert mod_spec.loader is not None
mod_spec.loader.exec_module(mod)


class FirstWaveMatrixTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inventory = inv.load_inventory(INV_DIR / "manifest_robodojo42_rsi_v1.json")

    def test_default_matrix_has_312_score_free_rows(self):
        matrix = mod.compile_matrix(inventory=self.inventory)
        self.assertEqual(matrix["task_count"], 12)
        self.assertEqual(matrix["row_count"], 312)
        self.assertEqual(sum(r["phase"] == "playground" for r in matrix["rows"]), 24)
        self.assertEqual(sum(r["phase"] == "direct_exam" for r in matrix["rows"]), 144)
        self.assertEqual(sum(r["phase"] == "transfer_exam" for r in matrix["rows"]), 144)
        self.assertFalse(matrix["score_boundary"]["official_score_imported"])
        self.assertTrue(mod.validate_matrix(matrix, inventory=self.inventory))

    def test_perturbations_are_paired_to_same_task_seed_and_phase(self):
        matrix = mod.compile_matrix(inventory=self.inventory, seeds=(3,))
        rows = {r["run_id"]: r for r in matrix["rows"]}
        for row in matrix["rows"]:
            if row["phase"] == "playground" or row["condition"] == "clean":
                continue
            clean = rows[row["paired_clean_id"]]
            self.assertEqual(clean["task_id"], row["task_id"])
            self.assertEqual(clean["seed"], row["seed"])
            self.assertEqual(clean["phase"], row["phase"])
            self.assertEqual(clean["condition"], "clean")

    def test_transfer_always_sources_direct_clean(self):
        matrix = mod.compile_matrix(inventory=self.inventory, seeds=(0,))
        rows = {r["run_id"]: r for r in matrix["rows"]}
        for row in matrix["rows"]:
            if row["phase"] != "transfer_exam":
                continue
            source = rows[row["source_exam_id"]]
            self.assertEqual(source["phase"], "direct_exam")
            self.assertEqual(source["condition"], "clean")
            self.assertEqual(source["task_id"], row["task_id"])
            self.assertEqual(source["seed"], row["seed"])

    def test_ood_requires_explicit_exposure_contract(self):
        with self.assertRaisesRegex(mod.MatrixError, "exposure contract"):
            mod.compile_matrix(inventory=self.inventory, include_ood=True)
        matrix = mod.compile_matrix(inventory=self.inventory, include_ood=True,
                                    ood_exposure_contract=True, seeds=(0,))
        self.assertIn("ood_unseen_object", matrix["conditions"])
        self.assertEqual(matrix["row_count"], 180)

    def test_digest_and_score_boundary_are_fail_closed(self):
        matrix = mod.compile_matrix(inventory=self.inventory, seeds=(0,))
        bad = copy.deepcopy(matrix)
        bad["rows"][0]["status"] = "executed"
        with self.assertRaisesRegex(mod.MatrixError, "cannot claim executed"):
            mod.validate_matrix(bad, inventory=self.inventory)


if __name__ == "__main__":
    unittest.main()

