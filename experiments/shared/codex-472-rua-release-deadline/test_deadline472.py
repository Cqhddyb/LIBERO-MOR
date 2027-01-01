"""No simulation, request, reset or replay; test tapes are constructed in memory."""
from copy import deepcopy
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import deadline472 as d
from deadline472 import clock as c


class Timing(unittest.TestCase):
    def setUp(self):
        row = lambda g: struct.pack('<7f', *([.125]*6), g)
        self.left = row(-0.)*2 + row(-1.)*3
        self.right = row(-0.)*2 + row(1.)*3

    def test_integer_deadlines(self):
        for factor,mode in ((1,'full'), (4,'quarter')):
            t = c.TICK_NS*factor
            for elapsed, due in ((1,1),(t-1,1),(t,1),(t+1,2),(4*t,4)):
                x = c.schedule(5,2,elapsed,mode)
                self.assertEqual(x['required'],due)
                self.assertEqual(x['remaining'],max(0,3-due))
        self.assertEqual(c.schedule(5,2,100000000000,'lockstep')['remaining'],3)

    def test_hold(self):
        actual = c.apply(self.left,2,50000001,'full')
        self.assertEqual(actual,self.left[:56] + (bytes(24)+struct.pack('<f',-0.))*2+self.left[56:84])
        self.assertEqual(c.apply(self.left,2,1,'lockstep'),self.left)

    def test_censored(self):
        x = c.pair(self.left,self.right,2,150000000,'full')
        self.assertEqual(x['distinct_tapes'],1)
        self.assertIsNone(x['first_difference'])
        self.assertIsNone(x['first_response'])
        self.assertTrue(x['preview'])

    def test_delivered_but_indistinguishable(self):
        x = c.pair(self.left,self.left[:112]+self.right[112:],2,1,'full')
        self.assertEqual(x['remaining'],2)
        self.assertEqual(x['first_response'],4)
        self.assertIsNone(x['first_difference'])

    def test_receipts(self):
        tapes = [c.apply(src,2,1,'full') for src in [self.left,self.right]]
        check = lambda a: c.pair(self.left,self.right,2,1,'full',received=a)
        self.assertFalse(check(tapes)['preview'])
        for wrong in (tapes[::-1], [tapes[0]+bytes(28),tapes[1]], [tapes[0][:80]+bytes(4)+tapes[0][84:],tapes[1]]):
            with self.assertRaises(ValueError):
                check(wrong)

    def test_invalid(self):
        for n in (-1, 0, True, .5, 2**63):
            with self.assertRaises(ValueError):
                c.schedule(5,2,n,'full')
        for raw in (self.left[1:],struct.pack('<f',float('nan'))+self.left[4:],self.right):
            with self.assertRaises(ValueError):
                c.pair(raw,self.right,2,1,'full')
        with self.assertRaises(ValueError):
            c.pair(self.left,self.right,3,1,'full')


class Frozen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cells = d.originals()
        cls.plan = d.read(d.HERE/'plan.json')

    def test_coverage(self):
        d.verify(self.plan,self.cells)
        self.assertEqual(len(self.plan['entries']),112)
        self.assertEqual(sum(x['schedule']['remaining']==0 for x in self.plan['records']),16)

    def test_swap_delays(self):
        for field in ('roundtrip_ns','remaining','charged'):
            plan = deepcopy(self.plan)
            plan['records'][0]['schedule'][field] += 1
            with self.assertRaises(ValueError):
                d.verify(plan,self.cells)

    def test_extra_alias(self):
        plan = deepcopy(self.plan)
        plan['records'][0]['keys'][1] = plan['records'][0]['keys'][0]
        with self.assertRaises(ValueError):
            d.verify(plan,self.cells)

    def test_bad_prefix(self):
        plan = deepcopy(self.plan)
        plan['records'][-1]['schedule']['source'].reverse()
        with self.assertRaises(ValueError):
            d.verify(plan,self.cells)


if __name__ == '__main__':
    unittest.main()
