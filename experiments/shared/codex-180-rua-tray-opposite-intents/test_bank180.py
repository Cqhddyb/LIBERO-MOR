from copy import deepcopy
import unittest

import bank180 as b


class Windows(unittest.TestCase):
    def test_frozen(self):
        self.assertEqual(b.encode(b.freeze()),b.encode(b.locked()))
        self.assertEqual([len(b.slots(i)) for i in range(-1,4)],[1,9,9,9,8])
        self.assertEqual(sorted(n for i in range(-1,4) for n in b.slots(i)),list(range(36)))
        self.assertTrue(all(x['reason']=='wrong_route' for x in b.locked()['excluded']))

    def sample(self):
        s = b.locked()['states'][0]
        actions = {}
        for arm,branch in s['branches'].items():
            win = [dict(tick=t,target_mask=3,grip=1 if arm=='delegate' else -1,other_finger=False,delta_z=.020)
                   for t in range(271,281)]
            actions[arm] = dict(proof=deepcopy(branch['proof']),window=win)
        return dict(slot=0,key=s['key'],actions=actions)

    def test_retention_needs_all_ten(self):
        self.assertTrue(b.judge(0,self.sample())['eligible'])
        for k,v in [('target_mask',1),('other_finger',True),('delta_z',.019999)]:
            doc = self.sample()
            doc['actions']['delegate']['window'][5][k] = v
            self.assertFalse(b.judge(0,doc)['eligible'])

    def test_missing_or_different_evidence(self):
        for k,v in [('states','x'),('target_mask',1),('opening',0.0),('strict',False)]:
            d = self.sample()
            d['actions']['direct']['proof'][k] = v
            with self.assertRaises(ValueError):
                b.judge(0,d)
        d = self.sample()
        d['actions']['delegate']['window'].pop()
        with self.assertRaises(ValueError):
            b.judge(0,d)

    def test_no_cross_room_or_cross_receiver_pair(self):
        left = dict(item='chocolate_pudding',room='kitchen',landing='plate',slot=0,layout=1,visual=True)
        right = dict(left,item='cream_cheese',slot=1)
        self.assertEqual(b.paired([right,left]),[[0,1]])
        for kw in ({'room':'study'},{'landing':'wooden_tray'},{'layout':0},{'visual':False}):
            self.assertFalse(b.paired([left,dict(right,**kw)]))
        with self.assertRaises(ValueError):
            b.paired([left,left])
