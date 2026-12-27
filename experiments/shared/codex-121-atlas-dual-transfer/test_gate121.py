from copy import deepcopy
import unittest

import gate121 as g


class Admission(unittest.TestCase):
    def test_roster(self):
        doc = g.locked()
        self.assertEqual(len(list(g.groups(doc))),90)
        self.assertEqual(len({j['semantic'] for j in doc['jobs']}),180)
        self.assertEqual([j['goal'] for j in doc['jobs'][:4]],['ap-br','ar-bp','ar-bp','ap-br'])
        self.assertEqual(doc['identity']['reset_seed'],60500)
        self.assertEqual(doc['budget'],560)

    def test_order_invariant_and_witness_required(self):
        rows = g.read(g.SOURCE,g.GRAPHS)
        self.assertEqual(list(g.choose(rows)),list(g.choose(rows[::-1])))
        for kind in ('wrong','duplicate','unknown'):
            broken = deepcopy(rows)
            if kind=='wrong':
                broken[0]['paired'] = not broken[0]['paired']
            elif kind=='duplicate':
                broken[0] = broken[1]
            else:
                broken[0]['workspace'] = 'invalid'
            with self.assertRaises(ValueError):
                list(g.choose(broken))

    def test_no_dual_faults_or_unmatched_handover(self):
        doc = g.locked()
        j = doc['jobs'][0]
        with self.assertRaises(ValueError):
            g.base.sim.Trial(j['scene'],j['init'],j['goal'],'zero').key(budget=560,**doc['identity'])
        with self.assertRaises(ValueError):
            g.admission.paired_goals(('ap-br','ap-br'))
        with self.assertRaises(ValueError):
            g.report(doc,[])
