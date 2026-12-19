"""Unit tests for claude-002 scope guards, queue scheduling, holdout seal, and privacy hygiene."""
from __future__ import annotations

import csv
import json
from pathlib import Path
import re
import sys
import unittest

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
sys.path.insert(0, str(HERE))

from pifast_worker import build_state8, quat2axisangle  # noqa: E402
from run_pifast import CORE_PROBES, EXT_PROBES, assert_scope, expected_queue_before  # noqa: E402

PRIVATE_PATTERN = re.compile(r'(/mnt/|/tmp/|/data/|chenqihang|5090-\d+|5090D-\d+)', re.IGNORECASE)


class Claude002Tests(unittest.TestCase):
    def test_scope_and_sealed_holdout_guards(self):
        for sealed in (7, 8, 9):
            with self.assertRaises(ValueError):
                assert_scope('diagnostic', sealed, 0, 10)
            with self.assertRaises(ValueError):
                assert_scope('dev', sealed, 0, 10)
        with self.assertRaises(ValueError):
            assert_scope('diagnostic', 0, 0, 10)
        with self.assertRaises(ValueError):
            assert_scope('diagnostic', 3, 0, 5)
        with self.assertRaises(ValueError):
            assert_scope('dev', 1, 0, 10)
        assert_scope('dev', 0, 0, 10)
        assert_scope('dev', 0, 0, 5)
        assert_scope('diagnostic', 3, 0, 10)

    def test_queue_residual_formula(self):
        # Horizon 10 across E0(280) -> E1(244) -> E4-static(235)
        self.assertEqual(expected_queue_before(0, 'E0', CORE_PROBES, 10), 0)
        self.assertEqual(expected_queue_before(0, 'E1', CORE_PROBES, 10), 0)
        self.assertEqual(expected_queue_before(0, 'E4-static', CORE_PROBES, 10), 6)
        self.assertEqual(expected_queue_before(1, 'E0', CORE_PROBES, 10), 5)
        # Horizon 5 across E0(280) -> E1(244) -> E4-static(235) matches pi0.5 (0, 0, 1, 0)
        self.assertEqual(expected_queue_before(0, 'E0', CORE_PROBES, 5), 0)
        self.assertEqual(expected_queue_before(0, 'E1', CORE_PROBES, 5), 0)
        self.assertEqual(expected_queue_before(0, 'E4-static', CORE_PROBES, 5), 1)
        self.assertEqual(expected_queue_before(1, 'E0', CORE_PROBES, 5), 0)
        # E0-only extension (280 % 10 == 0)
        self.assertEqual(expected_queue_before(2, 'E0', EXT_PROBES, 10), 0)

    def test_state8_and_zero_quat(self):
        st_zero = build_state8([0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 0.0], [0.0, 0.0])
        self.assertEqual(st_zero.shape, (8,))
        self.assertEqual(float(abs(st_zero).max()), 0.0)
        aa = quat2axisangle([0.0, 0.0, 0.0, 1.0])
        self.assertEqual(float(abs(aa).max()), 0.0)

    def test_published_artifacts_when_present(self):
        summary_path = HERE / 'summary.json'
        if not summary_path.is_file():
            return
        summary = json.loads(summary_path.read_bytes())
        self.assertTrue(summary['accepted'])
        self.assertFalse(summary['sealed_holdout_touched'])
        self.assertEqual(summary['sealed_holdout_tasks'], [7, 8, 9])
        self.assertEqual(summary['pifast_formal_trajectories'], {'E0': 160, 'E1': 48, 'E4_static': 48, 'total': 256})
        self.assertEqual(set(summary['stage5_e0_160']), {'intact', 'smol', 'oft', 'pi05', 'pifast'})
        self.assertEqual(set(summary['core48_3probe']), {'intact', 'smol', 'oft', 'pi05', 'pifast'})

        diag_files = sorted((HERE / 'diagnostic').glob('pifast-*.json'))
        self.assertEqual(len(diag_files), 40)
        for p in diag_files:
            txt = p.read_text(encoding='utf-8')
            self.assertIsNone(PRIVATE_PATTERN.search(txt), f'Private path leaked in {p.name}')
            doc = json.loads(txt)
            self.assertIn(doc['task_id'], (3, 4, 5, 6))
            self.assertEqual(len(doc['cells']), 4)

        for name in ('pifast_gate_5090.json', 'dev_summary.json', 'summary.json', 'pifast_conditions.csv', 'cross_model5_e0_160.csv', 'cross_model5_core48.csv'):
            p = HERE / name
            self.assertTrue(p.is_file(), name)
            self.assertLess(p.stat().st_size, 5 * 1024 * 1024, name)
            self.assertIsNone(PRIVATE_PATTERN.search(p.read_text(encoding='utf-8')), f'Private path leaked in {name}')

        with (HERE / 'pifast_conditions.csv').open(encoding='utf-8', newline='') as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 160)
        core = [r for r in rows if int(r['init']) <= 2]
        self.assertEqual(len(core), 48)
        self.assertEqual(sum(int(r['e4_confirmed']) for r in core), 48)


if __name__ == '__main__':
    unittest.main()
