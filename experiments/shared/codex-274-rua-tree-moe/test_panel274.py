from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import base274 as base
from base274 import old, panel, tree


class Panel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bank = old.bank()
        cls.reference = base.historical()
        cls.subs = base.archived()[0]

    def test_archives_and_execution_modes(self):
        self.assertEqual(base.pin(self.reference),'6d0fe21f26d1f4dc68a8b390d1e0673929b50dca07a8782d51c6ed9c5f02bf3a')
        t = self.reference['panel']['transfer']
        self.assertEqual([v['distinct_identical_inputs'] for v in t['comparisons'][0]['matched_inputs'].values()],
                         [8,10,16,10])
        self.assertEqual([self.reference['meter']['transfer'][k]['calls'] for k in ('8B','2B')],[128,88])
        self.assertEqual([sum(p['distinct_inputs'].values()) for p in t['peers'].values()],[88,88])

    def test_forced_tail_holds_upstream_fixed(self):
        t = self.reference['panel']['transfer']['peers']
        for name,a,b,opps in (('8B',15,20,10),('2B',12,24,12)):
            report = t[name]; v = report['same_upstream_tails']['combined']
            self.assertEqual(v['actual_per_opportunity'],tree.fraction(a,32))
            self.assertEqual(v['either_tail_upper_bound'],tree.fraction(b,32))
            self.assertEqual(v['selected_to_either']['gained'],b-a)
            self.assertEqual(report['selected']['eligible_pairs'],tree.fraction(opps,16))
            self.assertEqual(sum(report['first_observed_discrepancy'].values()),32)
        self.assertEqual(t['2B']['normal_and_blocked']['verified_per_scheduled'],tree.fraction(0,16))

    def test_identical_answers_same_inputs(self):
        subs = {k:self.subs['2B'] for k in ('a','b','c')}
        report = panel.compare(self.bank,subs)
        for p in report['dev']['comparisons']:
            self.assertEqual(p['combined']['strict']['lost'],0)
            self.assertEqual(sum(x['distinct_identical_inputs'] for x in p['matched_inputs'].values()),22)
            self.assertTrue(all(x['agree_when_legal']['rate']==1 for x in p['matched_inputs'].values()))

    def test_missing_tail_is_not_a_physical_failure(self):
        for stage in range(4):
            def decide(k,t,rgb):
                if 'Inspect the final scene.' in t: n = 3
                elif 'Inspect the gripper now.' in t: n = 2
                elif 'Where should the robot now attempt placement?' in t: n = 1
                else: n = 0
                return 'INVALID' if n==stage else tree.wire.OPTIONS[n][0]
            _,answers = self.bank.play(decide)
            subs = {'control':self.bank.transcript(answers),'peer':self.subs['8B']}
            d = panel.compare(self.bank,subs)['transfer']
            c = d['peers']['control']; a = c['same_upstream_tails']['combined']
            self.assertEqual(a['routed_to_handback'],32 if stage>=2 else 0)
            self.assertEqual(a['outcomes_observed'],32 if stage==3 else 0)
            self.assertEqual(c['all_four']['complete'],8 if stage==3 else 0)
            self.assertEqual(d['comparisons'][0]['combined']['both_observed'],32 if stage==3 else 0)
            if stage==3:
                self.assertGreater(c['selected']['combined']['verified_strict_per_registered']['n'],0)

    def test_reject_misalignment_and_extra_answers(self):
        rows = panel.selected(self.bank,self.subs['8B'])
        with self.assertRaises(ValueError):
            panel.agreement(rows,rows[::-1])
        with self.assertRaises(ValueError):
            panel.panel(self.bank,rows[:8],'transfer')
        for variant in ('missing','duplicate','foreign'):
            sub = deepcopy(self.subs['8B']); a = sub['answers']
            if variant=='missing': a.pop()
            if variant=='duplicate': a.append(a[0])
            if variant=='foreign': a.append(dict(question='0'*64,answer='RETRACT'))
            with self.assertRaises(ValueError):
                panel.selected(self.bank,sub)


if __name__=='__main__':
    unittest.main()
