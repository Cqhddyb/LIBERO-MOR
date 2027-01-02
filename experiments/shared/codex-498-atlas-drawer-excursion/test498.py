"""Procedural negatives only; no reset or motion request."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from panel498 import design,task

START = [-150000,400,500]


def path(d,n=20):
    up = [(d*i//10,1) for i in range(1,11)]
    down = [(d*i//10,1) for i in range(9,-1,-1)]
    trace = up + [(d,1)]*(n-1) + down
    trace += [(0,0)]*(280-len(trace))
    return [[START[0]+x,400,500,0,0,b,1,1] for x,b in trace]


class Excursion(unittest.TestCase):
    def test_pairs(self):
        groups = design()['groups']
        self.assertEqual((len(groups),len(set(g['surface'] for g in groups))),(8,4))
        for i in range(8):
            a,left = task.generate(i,0)
            b,right = task.generate(i,1)
            self.assertEqual(a['reset'],b['reset'])
            self.assertEqual(left.replace('four','eight'),right)
            self.assertNotEqual(a['request'],b['request'])

    def test_tolerance(self):
        for choice,goal in enumerate(task.DEPTHS):
            for delta in (-12001,-12000,0,12000,12001):
                trace = path(goal+delta)
                self.assertEqual(task.score(START,choice,trace)['strict'],abs(delta)<=12000)
                self.assertFalse(task.score(START,1-choice,trace)['low_impact'])

    def test_glance(self):
        # The six ramp points inside the tolerance band also count.
        result = task.score(START,0,path(40000,13))
        self.assertTrue(task.score(START,0,path(40000,14))['strict'])
        self.assertEqual((result['longest_dwell'],result['first_dwell'],result['strict']),(19,None,False))
        self.assertTrue(result['returned20'])

    def test_idle(self):
        for j in range(2):
            result = task.score(START,j,[START+[0,0,0,1,1]]*280)
            self.assertTrue(result['returned20'] and result['native_guard20'])
            self.assertFalse(result['strict'] or result['low_impact'])

    def test_both_directions(self):
        for lo,hi in [(0,10),(29,39)]:
            trace = path(40000)
            for row in trace[lo:hi]:
                row[5] = 0
            self.assertFalse(task.score(START,0,trace)['low_impact'])

    def test_exceeds_goal_after_dwell(self):
        trace = path(40000)
        trace[29][0] += 17000
        result = task.score(START,0,trace)
        self.assertTrue(result['first_dwell'] and result['returned20'])
        self.assertFalse(result['peak_ok'] or result['strict'])

    def test_held_then_lost(self):
        for col,val in [(0,-120000),(5,1)]:
            trace = path(80000)
            trace[-20][col] = val
            result = task.score(START,1,trace)
            self.assertEqual(result['first_restore20'],59)
            self.assertTrue(result['restore_lost'])
            self.assertFalse(result['low_impact'])

    def test_safety(self):
        for k,v in [(2,-7500),(3,5001),(4,5001),(6,0),(7,0)]:
            trace = path(40000)
            trace[1][k] = v
            self.assertFalse(task.score(START,0,trace)['low_impact'])
        trace = path(40000)
        for t in range(3):
            trace[t][5] |= 16
            r = task.score(START,0,trace)
            self.assertFalse(r['strict'])
            self.assertEqual(r['low_impact'],t<2)

    def test_incomplete_or_invalid(self):
        trace = path(40000)
        for tr in (trace[:-1],trace+trace):
            with self.assertRaises(ValueError):
                task.score(START,0,tr)
        for k,x in [(0,float('nan')),(2,True),(5,32),(6,2),(7,False)]:
            trace[0][k] = x
            with self.assertRaises(ValueError):
                task.score(START,0,trace)
            trace = path(40000)


if __name__=='__main__':
    unittest.main()
