from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("plan352", HERE / "plan352.py")
assert spec and spec.loader
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)


class Plan352Test(unittest.TestCase):
    def test_plan_is_plan_only_and_has_unique_cells(self):
        plan = mod.build_plan()
        self.assertTrue(mod.validate_plan(plan))
        self.assertEqual(len(plan["cells"]), 24)
        self.assertEqual(len({cell["trial_key"] for cell in plan["cells"]}), 24)
        self.assertEqual(plan["physical_trials"], 0)
        self.assertFalse(plan["simulation_issued"])
        self.assertFalse(plan["scores_eligible"])

    def test_selected_strata_are_exactly_three_candidates_and_two_sides(self):
        plan = mod.build_plan()
        strata = {(c["candidate_index"], c["side"]) for c in plan["cells"]}
        self.assertEqual(strata, {(i, s) for i in (0, 9, 22) for s in ("1", "2")})

    def test_any_issued_or_scored_cell_is_rejected(self):
        plan = mod.build_plan()
        plan["cells"][0]["issued"] = True
        with self.assertRaises(mod.PlanError):
            mod.validate_plan(plan)


if __name__ == "__main__":
    unittest.main(verbosity=2)
