"""Artificial support with non-monotone success, expired and unmeasured answers."""
from dataclasses import replace
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2]/'scripts')]
import outcomes483 as stats


def synthetic():
    points = []
    for start in (1,6,8,15):
        for role in range(4):
            for loss in (2,9):
                ends = {}
                for lag in stats.GRID:
                    success = lag in ((1,4,8) if loss == 2 else (0,4))
                    # Two distinct commands may leave an identical successful path.
                    state = 8 if loss == 2 and lag == 4 else lag
                    ends[lag] = stats.End(success, success, True, 70000, 21 if success else 13,
                                           f'commands-{start}-{role}-{loss}-{lag}', f'state-{start}-{role}-{loss}-{state}')
                points.append(stats.Point(start, role, loss, ends))
    return points


class Tests(unittest.TestCase):
    def setUp(self):
        self.rows = synthetic()
        self.patch = [True]*32

    def test_same_total(self):
        stats0 = stats.by_lag(self.rows, self.patch)
        first, last = stats0['0'], stats0['8']
        self.assertEqual(first['strict']['hits'], last['strict']['hits'])
        self.assertEqual(first['strict']['rescue'], first['strict']['harm'])
        self.assertEqual(first['strict']['harm'], 16)
        self.assertEqual(last['strict']['rescue'], 0)
        self.assertEqual(last['would_write'], 0)
        self.assertEqual(last['changed_states'], 0)
        self.assertEqual(first['changed_commands'], 32)
        self.assertEqual(first['changed_states'], 32)
        self.assertEqual(stats0['4']['changed_states'], 16)

    def test_window_not_a_threshold(self):
        card = stats.measurements(self.rows)
        self.assertEqual(card['points'][1]['rescued_at'], [0,4])
        self.assertEqual(card['points'][0]['harmed_at'], [0,7])
        self.assertEqual(card['by_loss']['7']['9']['strict']['hits'], 0)
        self.assertEqual(stats.by_lag(self.rows,self.patch)['4']['requests_both'], 16)

    def test_real_rounding(self):
        r = stats.response(self.rows, self.patch, [350_000_000,350_000_001]*16)
        x = r['observed_wait']
        self.assertEqual((r['min_lag'], r['max_lag']), (7,8))
        self.assertEqual(x['would_write'], 16)
        self.assertEqual(x['strict']['hits'], 0)
        self.assertEqual(x['nominal20'], 32)
        self.assertEqual(x['has_authority'], 16)

    def test_no_interpolation(self):
        patch = [False, True]*16
        r = stats.response(self.rows, patch, [60_000_000]*32)['observed_wait']
        self.assertIsNone(r['strict'])
        self.assertEqual(r['strict_bounds'], [16,32])
        self.assertEqual(r['missing_indices'], list(range(1,32,2)))
        self.assertEqual(r['would_write'], 16)
        self.assertEqual(stats.response(self.rows,[False]*32,[60_000_000]*32)['observed_wait']['strict']['hits'], 16)

    def test_no_opportunity(self):
        card = stats.measurements(self.rows)['by_loss']['1']
        self.assertIsNone(card['2']['strict']['rescue_given_failure'])
        self.assertIsNone(card['9']['strict']['harm_given_pass'])
        self.assertEqual(card['9']['strict']['rescue_given_failure'], 0)

    def test_partial_or_invalid(self):
        for waits in [[1]*31, [True]*32, [0]*32, [1.0]*32, [120_000_000_000]*32]:
            with self.assertRaises(ValueError):
                stats.response(self.rows,self.patch,waits)
        with self.assertRaises(ValueError):
            stats.summarize(self.rows,[1]*32,[1]*32)
        with self.assertRaises(ValueError):
            stats.measurements(self.rows[::-1])
        with self.assertRaises(ValueError):
            replace(self.rows[0],ends={k:v for k,v in self.rows[0].ends.items() if k!=7})
        with self.assertRaises(ValueError):
            replace(self.rows[0],ends=dict(self.rows[0].ends) | {7:self.rows[0].ends[1]})


if __name__ == '__main__':
    unittest.main()
