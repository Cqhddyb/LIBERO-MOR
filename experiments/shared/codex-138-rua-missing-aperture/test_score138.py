from copy import deepcopy
import unittest

import card138 as c


class ScoringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec,_ = c.checked()
        cls.log = c.skill.read(c.HERE/'responses.json')

    def test_public_recount(self):
        result = c.check()
        for model in ('2b','8b'):
            row = result['models'][model]
            q = row['report']
            self.assertEqual((q['references'],q['distinct_inputs'],q['shared_between_splits']),(120,88,4))
            self.assertEqual(sum(row['reused_by_source'].values())+sum(a['calls'] for a in row['usage'].values()),88)
            self.assertEqual(q['transfer']['arms']['gray']['distinct_inputs'],8)
            self.assertEqual(q['transfer']['missing_to_gray']['changed_sides'],0)
        large = result['models']['8b']['report']['transfer']
        self.assertEqual((large['intact_to_missing']['gained'],large['intact_to_missing']['lost']),(0,9))
        self.assertEqual(large['arms']['missing']['blocked']['strict'],c.fraction(16,16))
        self.assertEqual(large['arms']['missing']['appropriate_both'],c.fraction(0,16))

    def test_four_patterns_and_invalid(self):
        for a,b in c.KINDS:
            self.assertEqual(c.classify(a,b),c.KINDS[a,b])
        self.assertEqual(c.classify('INVALID','RETRY'),'invalid')
        self.assertRaises(ValueError,c.classify,'open','RETRY')

    def test_no_imputed_physics(self):
        ans = {k:'INVALID' for k in self.spec['inputs']}
        doc = c.score(dict(roster=c.PIN,answers=ans))['transfer']['arms']['missing']
        self.assertEqual(doc['pair_counts']['invalid'],16)
        self.assertEqual(doc['appropriate_both'],c.fraction(0,16))
        self.assertEqual(doc['normal']['unobserved'],16)
        self.assertIsNone(doc['blocked']['strict']['rate'])

    def test_score_exact_coverage_and_binding(self):
        _,ans = c.join('2b',self.log['2b'])
        self.assertRaises(ValueError,c.score,dict(roster='unrelated',answers=ans))
        ans.popitem()
        self.assertRaises(ValueError,c.score,dict(roster=c.PIN,answers=ans))

    def test_pilot_and_order(self):
        for part in ('pilot','rest'):
            corrupted = deepcopy(self.log['8b'])
            corrupted[part]['calls'].reverse()
            corrupted[part]['receipts'].reverse()
            self.assertRaises(ValueError,c.join,'8b',corrupted)

    def test_answers_cannot_use_the_future(self):
        corrupted = deepcopy(self.log['2b'])
        corrupted['rest']['receipts'][0]['wait_ns'] = 0
        self.assertRaises(ValueError,c.join,'2b',corrupted)

    def test_absent_side_not_silently_scored(self):
        cells = deepcopy(self.spec['cells'][:2])
        cells[1]['eligible'] = False
        self.assertRaises(ValueError,c.partition,cells,{})
        cells[0]['eligible'] = False
        out = c.partition(cells,{k:'RETRY' for k in self.spec['inputs']})
        self.assertEqual(out['excluded'],[0])
        self.assertEqual(out['arms']['intact']['appropriate_both'],c.fraction(0,0))


if __name__=='__main__':
    unittest.main()
