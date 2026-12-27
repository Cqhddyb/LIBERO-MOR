import unittest

import evaluate152 as e
from evaluate152 import x,p


class Allocation(unittest.TestCase):
    def test_disjoint(self):
        seen = set()
        for h in range(3):
            seq = []
            for lane,n in zip(e.LANES,[2,62,64],strict=True):
                keys = e.roster(h,lane)
                info = e.plan(h,lane)
                self.assertEqual(len(keys),n)
                self.assertEqual(info['keys'],[list(k) for k in keys])
                self.assertEqual(info['adapter']['interface']['revision'],e.proof()['arms'][h]['snapshot'])
                seen.update((h,k) for k in keys)
                seq.extend(keys)
            self.assertCountEqual(seq,x.val_keys()+e.fit(h))
            self.assertEqual(len(set(e.fit(h))),8)
            self.assertNotIn(p.DEV[h],[x.example(k)['target'] for k in e.fit(h)])
            self.assertEqual(e.roster(h,-1),[(h,40,'original',a) for a in 'AB'])
        self.assertEqual(len(seen),384)

    def test_scope(self):
        for h,lane in ((True,0),(3,0),(0,-2),(0,2)):
            self.assertRaises(ValueError,e.plan,h,lane)
        self.assertRaises(ValueError,e.pilots,[])
        self.assertRaises(ValueError,e.verify,dict(plan=e.plan(1,0),rows=[],ledger=''),0,0)
        self.assertRaises(ValueError,e.verify,dict(plan=e.plan(0,0),rows=[],ledger=''),0,0)


if __name__=='__main__':
    unittest.main()
