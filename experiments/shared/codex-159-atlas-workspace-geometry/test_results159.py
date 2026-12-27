from copy import deepcopy
import unittest

import card159 as c
import gate159 as t


class Published(unittest.TestCase):
    def test_every_row(self):
        doc = c.check()
        self.assertEqual((doc['neutral_ticks'], doc['policy_calls']), (720,0))
        self.assertEqual(doc['eligible_groups'],[])
        self.assertTrue(all(g['q0_equal'] for g in doc['groups']))
        for v in doc['by_room'].values():
            self.assertEqual((v['starts'],v['legacy'],v['internal'],v['target'],v['strict']), (8,5,8,4,0))
        for room,delta in (('kitchen',[0,0,0]),('study',[-110,0,-33])):
            bounds = doc['by_room'][room]['offset_range_mm_vs_main']
            for key in ('handle_from_base','knob_from_base','handle_from_tcp','knob_from_tcp'):
                self.assertEqual(bounds[key], [[v,v] for v in delta])

    def test_reasons_are_not_mutually_exclusive(self):
        rows = c.evidence()
        self.assertRaises(ValueError,t.project,1,rows[0])
        self.assertRaises(ValueError,t.report,rows[::-1])
        d = deepcopy(rows[0])
        d['body']['limits'][0][1] += 0.001
        self.assertRaises(ValueError,t.project,0,d)
        d = deepcopy(rows[0])
        d['body']['positions']['base'][0] = float('nan')
        self.assertRaises(ValueError,t.project,0,d)
        d = deepcopy(rows[0])
        d['body']['cabinet'] = []
        self.assertFalse(t.project(0,d)['eligible'])

    def test_triples_all_or_none(self):
        # Counterfactual validator inputs only; never qualify any measured group this way.
        rows = c.evidence()
        for i in (3,4):
            rows[i]['body']['cabinet'] = []
        self.assertEqual(t.report(rows)['eligible_groups'],[])
        rows[5]['body']['cabinet'] = []
        self.assertEqual(t.report(rows)['eligible_groups'],[1])
