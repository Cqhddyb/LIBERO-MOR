import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import events310 as review
from events310 import judge as j


class Score(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entry = next(iter(review.p.released().values()))
        cls.task = cls.entry['task']
        cls.names,cls.goal,_ = j.bind(cls.task)

    def setUp(self):
        self.f = dict.fromkeys(self.names,'0'*560)
        self.a = dict.fromkeys(j.ATOMS,'0'*560)
        for field in self.goal:
            self.a[field] = '3'*560
        self.spare = dict(contact_ticks=0,max_mm=0,max_deg=0,within_limits=True)
        self.side = dict(by_body={self.names[-1]:self.spare},contact_ticks=0,minimal_effect=True)
        self.streams = dict(fingers=self.f,atoms=self.a,collateral=self.side)

    def result_flags(self):
        return j.score(self.task,self.streams)

    def test_reached_lost_and_reached_again(self):
        self.a[self.goal[0]] = '3'*15+'0'*535+'3'*10
        x = self.result_flags()
        self.assertEqual(x['first_strict'],10)
        self.assertTrue(x['followed'] and x['strict'])
        self.assertFalse(x['strict20'] or x['lost'])
        self.a[self.goal[0]] = '3'*30+'0'*530
        x = self.result_flags()
        self.assertTrue(x['strict20'] and x['lost'])
        self.assertEqual(x['local']['last'],[False,True])

    def test_late_not_zero(self):
        self.a[self.goal[0]] = '0'*550+'3'*10
        x = self.result_flags()
        self.assertEqual(x['first_strict'],560)
        self.assertFalse(x['followed'])
        self.assertIsNone(x['strict20'])
        self.assertTrue(x['strict'])

    def test_light_contact_and_displacement_are_separate(self):
        self.f[self.names[-1]] = '0'*558+'12'
        self.side['contact_ticks'] = self.spare['contact_ticks'] = 2
        self.spare.update(max_mm=10,max_deg=10)
        x = self.result_flags()
        self.assertTrue(x['tolerant'] and not x['strict'])
        self.f[self.names[-1]] = '0'*560
        self.spare.update(max_mm=10.1,within_limits=False)
        self.side.update(minimal_effect=False)
        x = self.result_flags()
        self.assertTrue(x['strict'] and not x['tolerant'])
        self.f[self.names[-1]] = '111'+'0'*557
        with self.assertRaises(ValueError):
            self.result_flags()
        self.side['contact_ticks'] = self.spare['contact_ticks'] = 3
        self.assertTrue(self.result_flags()['other_run3'])

    def test_no_swaps(self):
        t = copy.deepcopy(self.task)
        t['predicates'][1][2] = t['predicates'][0][2]
        for task in [t,dict(self.task,init=False),dict(self.task,arena='floor')]:
            with self.assertRaises(ValueError):
                j.score(task,self.streams)
        with self.assertRaises(ValueError):
            j.evaluate(self.entry,dict(request='other',streams=self.streams))
        self.a['br'] = '0'*559
        with self.assertRaises(ValueError):
            self.result_flags()

    def test_recorded_controls(self):
        self.assertEqual(review.check(),dict(controls=350,admitted=328,strict=339,witnessed=339,
                         policy_calls=0,score=None,ledger='96470dff387bee2d362000e74f33772be7b4f9e1253af1d569d42c65dc0e84be'))


if __name__=='__main__':
    unittest.main()
