from __future__ import annotations

import pathlib
import re
import tempfile
import unittest

from build_stage8_13arm_audit import EXPECTED_13_ARMS, build_stage8_audit, write_stage8_outputs


PRIVACY_PAT = re.compile(
    r"(/mnt/|/tmp/|/data\d*/|chenqihang|5090-\d+|4090-\d+|H20-\d+|H200-\d+|zp-nc\d+|172\.31\.)"
)


class TestStage8UnifiedAudit(unittest.TestCase):
    def test_all_13_arms_present_and_zero_dual_gate_overclaim(self) -> None:
        summary = build_stage8_audit()
        self.assertEqual(summary["total_arms_audited"], 13)
        self.assertEqual(tuple(a["arm"] for a in summary["arms"]), EXPECTED_13_ARMS)
        self.assertEqual(summary["dual_gate_passed_count"], 0)
        self.assertFalse(summary["sealed_holdout_touched"])

        by_arm = {a["arm"]: a for a in summary["arms"]}
        # C4 expert-only passes clean gate (-3.24 pp vs R0_ctrl) but fails repair gate
        self.assertTrue(by_arm["C4_joint_expert_12p5"]["clean_retention"]["clean_gate_pass"])
        self.assertFalse(by_arm["C4_joint_expert_12p5"]["has_unseen_repair_gain"])
        self.assertFalse(by_arm["C4_joint_expert_12p5"]["dual_gate_pass"])

        # R3_drop_recov and onmanifold_drop_12p5 achieve strong repair gains but fail clean retention
        self.assertEqual(by_arm["R3_drop_recov"]["unseen_core48"]["e4_strict"], 19)
        self.assertFalse(by_arm["R3_drop_recov"]["clean_retention"]["clean_gate_pass"])
        self.assertEqual(by_arm["onmanifold_drop_12p5"]["unseen_core48"]["e1_strict"], 32)
        self.assertEqual(by_arm["onmanifold_drop_12p5"]["unseen_core48"]["e4_other_run3"], 2)
        self.assertFalse(by_arm["onmanifold_drop_12p5"]["dual_gate_pass"])

    def test_export_and_privacy_hygiene(self) -> None:
        summary = build_stage8_audit()
        with tempfile.TemporaryDirectory() as td:
            paths = write_stage8_outputs(summary, pathlib.Path(td))
            for p in paths.values():
                self.assertTrue(p.is_file())
                txt = p.read_text(encoding="utf-8")
                self.assertIsNone(PRIVACY_PAT.search(txt), f"Privacy leak in {p.name}")


if __name__ == "__main__":
    unittest.main()
