"""Unit tests for claude-001 scoring parity, first-grasp reconstruction, holdout seal, and published summary."""
from __future__ import annotations

import csv
import json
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

    def test_published_pi05_artifacts_and_holdout_seal(self):
        summary = json.loads((HERE / 'summary.json').read_bytes())
        self.assertTrue(summary['accepted'])
        self.assertFalse(summary['sealed_holdout_touched'])
        self.assertEqual(summary['sealed_holdout_tasks'], [7, 8, 9])
        self.assertEqual(summary['pi05_formal_trajectories'], {'E0': 160, 'E1': 48, 'E4_static': 48, 'total': 256})

        diag_files = sorted((HERE / 'diagnostic').glob('pi05-*.json'))
        self.assertEqual(len(diag_files), 40)
        for p in diag_files:
            doc = json.loads(p.read_bytes())
            self.assertIn(doc['task_id'], (3, 4, 5, 6))
            self.assertNotIn(doc['task_id'], (7, 8, 9))
            self.assertEqual(len(doc['cells']), 4)

        with (HERE / 'pi05_conditions.csv').open(encoding='utf-8', newline='') as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 160)
        self.assertEqual(sum(int(r['e0_strict']) for r in rows), 101)
        self.assertEqual(sum(int(r['e0_relaxed']) for r in rows), 103)
        core = [r for r in rows if int(r['init']) <= 2]
        self.assertEqual(len(core), 48)
        self.assertEqual(sum(int(r['e4_confirmed']) for r in core), 48)
        self.assertEqual(sum(int(r['e1_strict']) for r in core), 39)
        self.assertEqual(sum(int(r['e4_strict']) for r in core), 26)


if __name__ == '__main__':
    unittest.main()
