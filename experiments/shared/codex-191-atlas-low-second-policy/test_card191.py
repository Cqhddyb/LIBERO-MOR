import unittest

import card191 as c
from card191 import original as a, p


class Comparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        parts = lambda folder:{-1:p.read(folder/'pilot.json')}
        _,cls.left = a.collect(p.first.locked(),a.PLAN,a.PILOT,parts(p.first.HERE))
        cls.doc,cls.right = a.collect(p.locked(),c.PLAN,c.PILOT,parts(p.HERE))

    def test_common_grid(self):
        self.assertIsNone(self.doc['scores'])
        x = c.contrast(self.left,self.right)
        self.assertEqual(x['single']['all']['strict'],dict(n=4,both=0,left_only=1,right_only=0,neither=3))
        self.assertEqual(x['single']['joint_failure_phase']['strict']['no_target_touch'],1)
        self.assertEqual(x['dual']['all']['strict']['neither'],2)
        self.assertEqual(x['dual']['by_workspace']['floor']['strict']['n'],0)

    def test_mismatch(self):
        self.assertRaises(ValueError,c.contrast,self.left,dict(list(self.right.items())[1:]))
        self.assertRaises(ValueError,c.union,self.left)

    def test_own_cadence(self):
        items = {t:v for t,v in self.right.items() if t.budget==560}
        self.assertRaises(ValueError,c.card.summary,items,single=False,horizon=10)
        x = c.card.summary(items,single=False,horizon=12)
        self.assertEqual(x['calls'],94)
        self.assertEqual(x['events']['strict20']['n'],0)
