from copy import deepcopy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'scripts'))
import vla_diag_atlas_process_coverage as x


class Profiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.contact = x.expand('contacts',x.rua.catalog('contacts'))
        cls.pairs = x.expand('pairs',x.rua.catalog('pairs'))

    def test_all_four_or_none(self):
        for subset in (self.contact[:3],self.contact[1:],self.pairs[1:],self.pairs+self.pairs[:2]):
            with self.assertRaises(ValueError):
                x.coverage(subset)
        for change in (dict(seed=99),dict(physical='abc'),dict(screen='def'),dict(side=True),dict(axis='order'),
                       dict(relations=[['touch','no',2]]),dict(relations=self.contact[1]['relations'])):
            part = deepcopy(self.contact[:4])
            part[0].update(change)
            with self.assertRaises(ValueError):
                x.coverage(part)

    def test_same_goal_does_not_imply_equal_spec(self):
        part = deepcopy(self.contact[:4])
        self.assertTrue(x.matched(part))
        part[0]['without_language'] = 'different'
        self.assertFalse(x.matched(part))
        self.assertEqual(x.coverage(part)['same_goal_groups'],1)
        self.assertEqual(x.coverage(part)['identical_except_instruction']['requests'],0)
        part[0]['goal'] = 'different'
        self.assertEqual(x.coverage(part)['same_goal_groups'],0)
        for prompt in ('t','u'):
            with self.assertRaises(ValueError):
                x.fields('  (:language t)\n  (:language t)\n  (:goal (And x))\n',prompt)

    def test_coverage_is_not_completion(self):
        part = self.contact[:4]
        outcome = {r['request']:r['side']!=0 for r in part}
        counts = x.coverage(part,outcome)['outcomes']['identical_except_instruction']
        self.assertEqual(counts,dict(strict=3,requests=4,groups=1,any_in_group=1,all_in_group=0))
        for broken in (dict(outcome,other=False),{},dict.fromkeys(outcome,1)):
            with self.assertRaises(ValueError):
                x.coverage(part,broken)
        no = [r for r in self.pairs if r['axis']=='mover'][:2]
        ans = x.coverage(no,{r['request']:False for r in no})
        self.assertIsNone(ans['outcomes']['identical_except_instruction'])

    def test_axes_overlap(self):
        card = x.coverage(self.pairs+self.contact)
        self.assertEqual(card['all']['meanings'],28)
        self.assertEqual(sum(v['meanings'] for v in card['by_axis'].values()),32)
        self.assertEqual(card['identical_except_instruction']['support_by_surfaces'],{'4':12})

    def test_original_examples_and_invalid_seals(self):
        for panel,(name,pin,seal) in x.rua.EXAMPLES.items():
            plan = x.read(x.rua.SHARED/(name+'.json'))
            ev = x.rua.contacts.ref.read(x.rua.SHARED/(name+'.json.gz'))
            report = x.submitted(plan,pin,ev,seal)
            self.assertTrue(report['transport_fixture'])
            self.assertEqual(report['submitted']['all']['starts'],1)
            self.assertEqual(report['submitted']['all']['requests'],2 if panel=='pairs' else 4)
            with self.assertRaises(ValueError):
                x.submitted(plan,pin,ev,'0'*64)
            with self.assertRaises(ValueError):
                x.submitted(plan,'0'*64,ev,seal)


if __name__=='__main__':
    unittest.main()
