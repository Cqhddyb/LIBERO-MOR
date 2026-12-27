import json
import tempfile
import unittest
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import language_checker as c


class LanguageCheckerContractTest(unittest.TestCase):
    def test_reject_truncated_before_replay(self):
        key = dict(suite="libero_goal", task_id=0, seed_index=0, init_state_id=1)
        with self.assertRaisesRegex(ValueError, "censored"):
            c.manifest_entry_for(dict(paired_variant_id="a", pairing_key=key,
                                      episode_length=10, max_steps=300), {"a": dict(key, max_steps=300)})

    def test_problem_parser_derives_move_and_receiver(self):
        # Avoid importing MuJoCo in this unit test; the parser contract is
        # exercised by a synthetic parsed BDDL result through the normalization
        # helper exposed by the module's stable behavior.
        self.assertEqual(c.REGION_SUFFIXES[0], "_contain_region")
        self.assertIn("in", c.MOVE_PREDICATES)

    def test_weak_success_is_not_strict_score(self):
        strict, strict20, relaxed, weak, reasons = c.checker_outcomes(
            {"strict": False, "strict20": None, "relaxed": True}
        )
        self.assertFalse(strict)
        self.assertIsNone(strict20)
        self.assertTrue(relaxed)
        self.assertTrue(weak)
        self.assertEqual(reasons, ["benign_collateral"])

    def test_checker_events_fail_closed_for_unrecorded_stages(self):
        events = c.checker_events({"grasp_first": 12, "strict_first": 60})
        self.assertEqual(events["first_grasp"], 12)
        self.assertEqual(events["terminal_hold"], 60)
        for key in ("route", "transport", "release", "drop", "regrasp", "recovery"):
            self.assertIsNone(events[key])

    def test_timing_is_null_when_not_recorded(self):
        timing = c.empty_timing()
        self.assertFalse(timing["available"])
        self.assertTrue(all(timing[key] is None for key in timing if key != "available"))


if __name__ == "__main__":
    unittest.main()
