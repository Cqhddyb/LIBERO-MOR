"""Negative checks for the interrupted ledger. No physics, issuance or outcome imputation."""
import copy
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import finish372 as u
from finish372 import a


class TestStop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p,cls.result = a.lock(),a.fit()
        cls.rows = a.read(u.STOP)
        cls.before,cls.after = u.partition(cls.p)

    def test_keys(self):
        order = u.order_for(self.p,self.result)
        self.assertEqual(order['spent'],u.SPENT)
        self.assertEqual([sum(c['lane']==i for c in self.after) for i in range(4)],[13,13,9,9])
        earlier = {r['key'] for r in self.rows}
        self.assertFalse(earlier.intersection(order['keys']))
        self.assertEqual(len(earlier.union(order['keys'])),104)
        self.assertEqual({c['key'] for c in self.before},earlier)
        self.assertEqual(len([r for r in self.rows if 'replayed' in r]),59)
        self.assertRaises(ValueError,u.partition,dict(self.p,hz=10))

    def test_unknown_closed(self):
        rows = copy.deepcopy(self.rows)
        r = next(r for r in rows if r['key']==u.UNKNOWN)
        self.assertNotIn('motion',r)
        r['strict'] = False
        self.assertRaises(ValueError,u.check_rows,self.before,rows,self.result)
        self.assertRaises(ValueError,u.check_rows,self.before,self.rows[:-1],self.result)
        self.assertRaises(ValueError,u.check_rows,self.before,self.rows[::-1],self.result)
        self.assertRaises(ValueError,u.complete,self.p,self.result,self.rows[:44])
        self.assertRaises(ValueError,a.recount,self.p,'tail',self.rows)


if __name__=='__main__':
    unittest.main()
