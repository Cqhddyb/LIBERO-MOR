import copy
import unittest

import run191
import plan191 as p


class SecondPanel(unittest.TestCase):
    def test_paired_not_repeated(self):
        left = p.first.locked()
        right = p.locked()
        self.assertEqual(right[1],'b976dd4d431b7a2c7e20cba576b289915409ac9e9a5d198f9c37f6a931cf6851')
        self.assertTrue(set(left[0]['keys']).isdisjoint(right[0]['keys']))
        self.assertEqual(240,len(set(right[0]['keys'])))
        for i in range(240):
            a,b = (p.branch(panel,i) for panel in (left,right))
            self.assertEqual(a[:2],b[:2])
            self.assertEqual(a[2]['proof'],b[2]['proof'])
            self.assertNotEqual(a[2]['profile'],b[2]['profile'])

    def test_native_chunk(self):
        doc,_ = p.locked()
        self.assertEqual(doc['horizon'],12)
        ticks = [p.branch(p.locked(),i)[0].budget for i in range(240)]
        self.assertEqual(sum(ticks),89600)
        self.assertEqual(sum(len(range(1,t+1,doc['horizon'])) for t in ticks),7600)
        self.assertEqual([len(p.slots(s)) for s in range(-1,6)],[6,42,42,42,36,36,36])

    def test_bad_worker_or_first_policy_ticket(self):
        doc,pin = copy.deepcopy(p.locked())
        doc['identity'] = p.first.locked()[0]['identity']
        with self.assertRaises(ValueError):
            p.branch((doc,pin),0)
        tag = p.branch(p.first.locked(),0)[2]
        with self.assertRaises(ValueError):
            p.check(p.locked(),0,dict(ticket=tag,exclusive_at_end=True,result={}))
