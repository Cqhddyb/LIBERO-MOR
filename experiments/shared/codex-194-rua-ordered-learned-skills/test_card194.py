from copy import deepcopy
import unittest

import card194 as c


class SkillCard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = c.read(c.HERE/'pilot.json')
        cls.flags = c.matched(0,cls.docs)

    def test_pilot_not_counted_twice(self):
        d = c.collect({-1:self.docs})
        self.assertIsNone(d['scores'])
        self.assertEqual(d['verified_pairs'],1)
        self.assertEqual(d['pending'],list(range(2,22)))
        self.assertRaises(ValueError,c.collect,{-1:self.docs,0:self.docs})
        self.assertRaises(ValueError,c.matched,0,self.docs[:1])
        self.assertRaises(ValueError,c.matched,0,self.docs[::-1])

    def test_terminal_local_not_the_first_segment(self):
        vals = list(zip((self.flags[k] for k in c.ORDERS),self.docs,strict=True))
        summary = c.arm_summary(vals)
        self.assertEqual((summary['eligible'],summary['lost'],summary['retained']),(2,2,0))
        self.assertEqual(summary['counts']['strict'],0)
        self.assertEqual(summary['at_end'],dict(both=0,only_first=0,only_second=1,neither=1))
        self.assertEqual(summary['grants']['queries'],112)
        self.assertEqual(summary['grants']['actionable'],110)

    def test_no_credit_for_first_completion_absent_at_transition(self):
        row = dict(self.flags['sentence'],first_local=False,first_final=True,first_lost=False,both_final=True)
        summary = c.arm_summary([(row,self.docs[0])])
        self.assertEqual(summary['at_end']['both'],1)
        self.assertEqual((summary['eligible'],summary['retained']),(0,0))
        self.assertEqual(sum(summary['at_end_given_first_local'].values()),0)

    def test_tampering(self):
        for loc in ('views','commands','wire','deadline','exclusive','physical'):
            ds = deepcopy(self.docs)
            d = ds[1]
            if loc=='views': d['views'][0][0]='a'*64
            if loc=='commands': d['prefix']['commands']='a'*64
            if loc=='wire': d['wire']['queries'][28]['prompt']=d['wire']['queries'][27]['prompt']
            if loc=='deadline': d['wire']['elapsed_ns']=c.host.WALL_NS
            if loc=='exclusive': d['exclusive_at_end']=False
            if loc=='physical': d['physical']['process']['terminal']['strict']=True
            with self.subTest(loc=loc),self.assertRaises(ValueError):
                c.matched(0,ds)
