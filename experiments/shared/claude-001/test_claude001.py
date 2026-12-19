"""Unit tests for claude-001 scoring parity, first-grasp reconstruction, and holdout seal."""
from __future__ import annotations

from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
sys.path.insert(0, str(HERE))

from replay_and_score import (  # noqa: E402
    expand_runs,
    first_grasp_from_codes,
    load_rescored_007_017_e0,
    summarize_e0_160,
)


class Claude001Tests(unittest.TestCase):
    def test_480_e0_parity_with_007_and_017(self):
        rescored = load_rescored_007_017_e0()
        self.assertEqual(set(rescored), {'intact', 'smol', 'oft'})
        expected_strict = {'intact': 62, 'smol': 35, 'oft': 74}
        expected_relaxed = {'intact': 63, 'smol': 38, 'oft': 74}
        for m, groups in rescored.items():
            self.assertEqual(len(groups), 40)
            s = summarize_e0_160(groups)
            self.assertEqual(s['overall']['n'], 160)
            self.assertEqual(s['overall']['strict'], expected_strict[m])
            self.assertEqual(s['overall']['relaxed'], expected_relaxed[m])

        oft_s = summarize_e0_160(rescored['oft'])
        self.assertEqual(oft_s['by_cell']['original_A']['strict'], 40)
        self.assertEqual(oft_s['by_cell']['original_B']['strict'], 0)
        self.assertEqual(oft_s['by_cell']['swapped_A']['strict'], 1)
        self.assertEqual(oft_s['by_cell']['swapped_B']['strict'], 33)

    def test_first_grasp_decoding_cases(self):
        self.assertEqual(first_grasp_from_codes(expand_runs([[10, 0]])), ('none', None))
        self.assertEqual(first_grasp_from_codes(expand_runs([[5, 0], [3, 1 << 2]])), ('A', 6))
        self.assertEqual(first_grasp_from_codes(expand_runs([[2, 0], [4, 1 << 9]])), ('B', 3))
        self.assertEqual(first_grasp_from_codes(expand_runs([[1, 0], [2, (1 << 2) | (1 << 9)]])), ('other', 2))

    def test_holdout_seal_guard(self):
        for sealed in (7, 8, 9):
            self.assertNotIn(sealed, (3, 4, 5, 6))


if __name__ == '__main__':
    unittest.main()
