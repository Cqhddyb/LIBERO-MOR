from copy import deepcopy
from itertools import product
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import card266 as card
from card266 import joint, pin


class JointCoverage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan,cls.rows = card.imported('living','development')

    def score(self, rows):
        return joint.score(self.plan,pin(self.plan),rows,pin(rows))

    def test_raw_archives(self):
        import independent266
        for report in card.verified():
            direct = independent266.verify(report['split'])
            for name,stats in report['panels'].items():
                self.assertEqual(direct[name],stats['profiles']['strict']['patterns'])

    def test_development(self):
        self.assertEqual(card.development(),card.load(HERE/'development.json'))
        self.assertEqual(joint.freeze(self.plan),pin(self.plan))
        original = self.score(self.rows)
        self.assertEqual(original['trials'],8)
        self.assertEqual(original['profiles']['strict']['episodes'],6)
        reverse = self.score(self.rows[::-1])
        self.assertNotEqual(reverse.pop('ledger'),original.pop('ledger'))
        self.assertEqual(original,reverse)

    def test_identical_marginals_different_coverage(self):
        both = joint.profile(['1111','0000'])
        split = joint.profile(['1010','0101'])
        self.assertEqual(both['cells'], split['cells'])
        self.assertEqual(both['all_four_bounds'],[0,1])
        self.assertEqual((both['all_four'],split['all_four']),(1,0))
        self.assertEqual((both['any_family'],split['any_family']),(1,2))

    def test_intersection_bounds_are_sharp(self):
        outcomes = {}
        for pair in product([''.join(x) for x in product('01',repeat=4)],repeat=2):
            result = joint.profile(pair)
            by_cell = outcomes.setdefault(tuple(result['cells']), (set(),result['all_four_bounds']))
            by_cell[0].add(result['all_four'])
        for values,bounds in outcomes.values():
            self.assertEqual(bounds,[min(values),max(values)])

    def test_incomplete_and_replayed(self):
        for bad in (self.rows[:-1], self.rows+[self.rows[0]], self.rows[1:]+[self.rows[1]]):
            with self.assertRaises(ValueError):
                self.score(bad)
        for field,value in (('ticks',279),('ticks',280.),('policy',pin('other')),('plan',pin('other')),
                            ('mask',True),('held',1),('recovery',None),('replay',None),('end',None),
                            ('prefix140',None),('prefix220',None),('changed',[221]),('declaration','TIMEOUT')):
            with self.subTest(field=field),self.assertRaises(ValueError):
                self.score([dict(self.rows[0],**{field:value})]+self.rows[1:])
        with self.assertRaises(ValueError):
            joint.score(self.plan,pin(self.plan),self.rows,pin(self.rows[::-1]))

    def test_mixed_identity_or_role(self):
        for k,v in (('initial','ar'),('interrupted',0),('final','ar'),('id',pin('foreign')),('start',pin('other'))):
            with self.subTest(field=k),self.assertRaises(ValueError):
                rows = deepcopy(self.rows)
                rows[0]['trial'][k] = v
                self.score(rows)
        for bad in ('repeat_start','repeat_id','missing','wrong_object'):
            plan = deepcopy(self.plan)
            first,second = plan['starts'][0]['requests']
            if bad=='repeat_start':
                plan['starts'] *= 2
            elif bad=='repeat_id':
                second['ids'][3] = first['ids'][0]
            elif bad=='missing':
                first['ids'].pop()
            else:
                second['initial'] = 'ap'
            with self.assertRaises(ValueError):
                joint.freeze(plan)

    def test_no_eligible_not_zero(self):
        for field,value in (('prefix140',pin('altered')),('prefix220',pin('altered')),('selected',None),
                            ('mask',1),('held',True)):
            rows = deepcopy(self.rows)
            for i in (0,4):
                rows[i][field] = value
            card_ = self.score(rows)
            self.assertIsNone(card_['feedback']['rate'])
            self.assertEqual(card_['profiles']['strict']['episodes'],6)
        rows = deepcopy(self.rows)
        for i in (1,5):
            rows[i]['changed'] = []
        self.assertEqual(self.score(rows)['feedback']['by_pair']['incomplete_block'],2)

    def test_self_reports_do_not_set_truth(self):
        original = self.score(self.rows)
        for answer in ('DONE','FAILED','INVALID'):
            result = self.score([dict(r,declaration=answer) for r in self.rows])
            self.assertEqual(original['profiles']['strict'],result['profiles']['strict'])
            self.assertEqual(result['profiles']['correct']['episodes'],{'DONE':6,'FAILED':2,'INVALID':0}[answer])

    def test_support_and_release_not_equivalent(self):
        rows = deepcopy(self.rows)
        end = rows[0]['end']
        end['finger_ticks']['p'] = 1
        before = self.score(self.rows)['profiles']
        after = self.score(rows)['profiles']
        self.assertEqual(after['strict']['episodes']+1,before['strict']['episodes'])
        self.assertEqual(after['tolerant'],before['tolerant'])


if __name__=='__main__':
    unittest.main()
