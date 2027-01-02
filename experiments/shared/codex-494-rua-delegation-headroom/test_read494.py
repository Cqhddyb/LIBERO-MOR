from pathlib import Path
from itertools import product
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from read494 import compare
from audit494 import verify


class Opportunity(unittest.TestCase):
    def test_full_transition(self):
        cells = list(product([False,True],repeat=2))
        a,b = zip(*product(cells,repeat=2))
        report = compare(a,b)
        verify(a,b,report)
        self.assertTrue(all(v==1 for row in report['matrix'].values() for v in row.values()))
        self.assertEqual(report['support_changed'],12)
        self.assertEqual(report['opposite_only'],2)

    def test_unchanged_score_with_opposite_action(self):
        a,b = [(True,False),(False,True)],[(False,True),(True,False)]
        effect = compare(a,b)
        verify(a,b,effect)
        self.assertEqual(effect['lost_but_recoverable'],2)
        self.assertEqual(effect['became_impossible'],0)
        self.assertEqual(effect['achievable']['passed_both_doses'],1)
        self.assertEqual(effect['original_best_fixed']['passed_both_doses'],0)

    def test_missing_or_ambiguous(self):
        a = [(False,False),(True,True)]
        b = [(True,False),(False,False)]
        effect = compare(a,b)
        verify(a,b,effect)
        self.assertEqual(effect['lost_but_recoverable'],0)
        self.assertEqual(effect['newly_possible'],1)
        self.assertEqual(effect['became_impossible'],1)
        for x in [a[:1],[(0,False)]*2,[(None,False)]*2]:
            with self.assertRaises(ValueError):
                compare(x,x)

    def test_wrong_matrix(self):
        a = [(False,False),(True,True)]
        effect = compare(a,a)
        effect['matrix']['both']['both'] -= 1
        with self.assertRaises(ValueError):
            verify(a,a,effect)


if __name__ == '__main__':
    unittest.main()
