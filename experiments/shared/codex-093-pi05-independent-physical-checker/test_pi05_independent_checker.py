import tempfile
import unittest
from pathlib import Path

import pi05_independent_checker as checker


class IndependentCheckerTests(unittest.TestCase):
    def test_parse_object_goal_and_contact_instances(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "task.bddl"
            path.write_text(
                """(define (problem x)\n(:goal (And (In soup_1 basket_1_contain_region) (On mug_1 flat_stove_1_cook_region)))\n)\n""",
                encoding="utf-8",
            )
            out = checker.parse_bddl_semantics(path)
            self.assertEqual(out["goal_predicates"], [["in", "soup_1", "basket_1_contain_region"], ["on", "mug_1", "flat_stove_1_cook_region"]])
            self.assertEqual(out["primary_targets"], ["soup_1", "mug_1"])
            self.assertEqual(out["allowed_receivers"], ["basket_1", "flat_stove_1"])

    def test_parse_open_goal_uses_fixture_instance_as_primary(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "task.bddl"
            path.write_text("(define (problem x) (:goal (And (Open wooden_cabinet_1_middle_region))))", encoding="utf-8")
            out = checker.parse_bddl_semantics(path)
            self.assertEqual(out["goal_predicates"], [["open", "wooden_cabinet_1_middle_region"]])
            self.assertEqual(out["primary_targets"], ["wooden_cabinet_1"])
            self.assertEqual(out["allowed_receivers"], [])

    def test_parser_rejects_missing_goal(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "task.bddl"
            path.write_text("(define (problem x) (:init (On a b)))", encoding="utf-8")
            with self.assertRaises(checker.CheckerError):
                checker.parse_bddl_semantics(path)

    def test_score_boundary_is_fail_closed(self):
        with self.assertRaises(checker.CheckerError):
            checker._need(False, "sealed")


if __name__ == "__main__":
    unittest.main()
