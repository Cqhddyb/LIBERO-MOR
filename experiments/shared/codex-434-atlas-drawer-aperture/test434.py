"""Offline synthetic witnesses, not command requests."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from aperture434 import task as a, design

START = [-150000,1000,2000]


def witness(target):
    return [[-150000+min(t,100)*(150000-target)//100,1000,2000,0,0,int(t<=100),1,1] for t in range(1,281)]


class Drawer(unittest.TestCase):
    def test_roster(self):
        groups = design()['groups']
        self.assertEqual((len(groups),len({g['surface'] for g in groups})),(8,4))
        self.assertEqual(len({q for g in groups for q in g['bddl']}),16)
        for i in range(8):
            (x,left),(y,right) = [a.generate(i,j) for j in range(2)]
            self.assertEqual(left.replace('five','ten'),right)
            self.assertEqual(x['reset'],y['reset'])
            self.assertNotEqual(x['request'],y['request'])

    def test_two_disjoint_intervals(self):
        for j,target in enumerate(a.GOALS):
            for err in (-12001,-12000,0,12000,12001):
                z = witness(target+err)
                self.assertEqual(a.score(START,j,z)['strict'],abs(err)<=12000)
                self.assertFalse(a.score(START,1-j,z)['strict'])

    def test_non_target(self):
        for k,b in ((1,6001),(2,7001),(3,5001),(4,5001),(6,0)):
            rows = witness(50000)
            rows[12][k] = b
            self.assertFalse(a.score(START,0,rows)['low_impact'])
        z = witness(50000)
        for i in range(3):
            z[i][5] |= 16
            score = a.score(START,0,z)
            self.assertFalse(score['strict'])
            self.assertEqual(score['low_impact'],i<2)

    def test_push_and_withdrawal(self):
        z = witness(100000)
        z[-20][5] = 1
        r = a.score(START,1,z)
        self.assertTrue(r['end_hit'] and r['held20'] and r['native_guard20'])
        self.assertFalse(r['strict'] or r['clear20'])
        for row in z:
            row[5] = 0
        self.assertFalse(a.score(START,1,z)['push'])
        r = a.score(START,1,witness(0))
        self.assertTrue(r['hit_then_left'])
        self.assertFalse(r['strict'])

    def test_idle_and_forgery(self):
        z = witness(150000)
        for j in range(2):
            self.assertFalse(a.score(START,j,z)['strict'])
        for bad in (z[:-1],z+z,[z[0][:-1]+[True]]+z[1:]):
            with self.assertRaises(ValueError):
                a.score(START,0,bad)
        with self.assertRaises(ValueError):
            a.generate(-1,1)


if __name__=='__main__':
    unittest.main()
