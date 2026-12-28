import unittest

import card190 as c


class LowPanelResult(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        doc,cls.rows = c.recount()
        cls.s = doc['scores']
        cls.pin = c.sha(c.encode(doc))

    def test_full_panel(self):
        self.assertEqual(self.pin,'7fffe59554b9319d30d2402a66a714b6ae1bba03c775a741b6988ea1fc486505')
        self.assertEqual(len(self.rows),240)
        self.assertEqual(sum(len(r['online']['query_ticks']) for _,r in self.rows.values()),8960)
        self.assertEqual(self.s['coverage']['semantics'],58)
        for kind,n in (('single',160),('dual',80)):
            a = self.s[kind]['all']
            self.assertEqual(sum(a['stages'].values()),n)
            self.assertEqual(a['steps'],44800)
            self.assertEqual(a['events']['strict']['n'],n)

    def test_opportunities_and_controls(self):
        a = self.s['single']['all']
        self.assertEqual(a['events']['lost_by_end']['n'],21)
        self.assertEqual(a['events']['strict20']['n'],19)
        self.assertEqual(self.s['dual']['all']['events']['strict20']['rate'],None)
        self.assertEqual(self.s['dual']['all']['targets_final_local'],[54,26,0])
        self.assertEqual(self.s['composition']['strict']['neither'],80)
        self.assertEqual(self.s['single']['coffee_to_floor']['strict'],
                         dict(n=80,both=3,left_only=4,right_only=9,neither=64))
        holdout = self.s['single']['placement_without_pilot_objects']
        self.assertEqual(sum(holdout['counts'].values()),144)
        self.assertEqual(holdout['counts']['other_object'],12)
