"""Exhaustive truth table and exact time boundaries, including non-monotone cases."""
from itertools import product
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[3]/'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from vla_diag_rua_recovery_clock import classify, opportunities, CATEGORIES


class TestClock(unittest.TestCase):
    def test_every_pattern(self):
        # A useful slot can disappear and return. Do not assume monotonicity.
        counts = {k:0 for k in CATEGORIES}
        for seq in product((False, True), repeat=9):
            slots = opportunities(seq)
            for d in range(9):
                self.assertEqual(d in slots['rescued_at'], seq[d] and not seq[8])
                self.assertEqual(d in slots['harmed_at'], seq[8] and not seq[d])
                for patch in (True, False):
                    row = classify(seq, patch, d*50_000_000)
                    counts[row['reason']] += 1
                    expected = seq[d if patch else -1]
                    self.assertIs(row['selected'], expected)
                    self.assertIs(row['would_write'], patch and d < 8)
                    cases = [expected, not patch and seq[d] and not seq[8], patch and not seq[d] and seq[8],
                             not (seq[8] or seq[d]) and seq[0], not (seq[8] or seq[d] or seq[0])]
                    self.assertEqual(sum(cases), 1)
                    self.assertEqual(row['reason'], CATEGORIES[cases.index(True)])
        self.assertTrue(all(counts.values()))

    def test_boundary(self):
        seq = [True]*8+[False]
        for i in range(8):
            on = classify(seq, True, i*50_000_000)
            after = classify(seq, True, i*50_000_000+1)
            self.assertEqual((on['remaining'],after['remaining']), (8-i,7-i))
        late = classify(seq, True, 6_500_000_000)
        self.assertEqual((late['lag'], late['applied_slot'], late['reason']), (130,8,'lost_opportunity'))
        self.assertTrue(classify(seq, True, 7, period_ns=1)['would_write'])

    def test_intermediate_only(self):
        seq = [False,True,False,True,False]
        self.assertEqual(opportunities(seq)['rescued_at'], [1,3])
        self.assertEqual(classify(seq, True, 100_000_000)['reason'], 'neither_immediate_nor_now')
        self.assertEqual(classify(seq, False, 50_000_000)['reason'], 'missed_rescue')

    def test_not_measured(self):
        for seq in ([], [True], [False,None], '10', [1,False], {1:True,0:False}):
            with self.assertRaises(ValueError):
                classify(seq, False, 0)
        for bad in (False, -1, 50.0):
            with self.assertRaises(ValueError):
                classify([True,False], True, bad)
        with self.assertRaises(ValueError):
            classify([True,False], 1, 45)
        with self.assertRaises(ValueError):
            classify([True,False], False, 1, period_ns=0)


if __name__ == '__main__':
    unittest.main()
