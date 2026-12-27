import unittest
from collections import Counter

import gate177 as g


class Complement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan,cls.pin = g.locked()
        cls.jobs = cls.plan['jobs']
        cls.old,cls.proof = g.previous.reference()

    def test_disjoint_including_exclusions(self):
        self.assertEqual(self.pin,'fb96564ada0f5c6f87ba86cb8e4639564fccf0fb5c7ed12a60b9fcec4ec4d631')
        remaining = {r['scene'] for r in self.jobs}
        reserved = {r['scene'] for r in self.old['jobs']}
        self.assertTrue(set(self.proof['rejected'])<=reserved)
        self.assertFalse(remaining & reserved)
        self.assertEqual(remaining|reserved,{r['scene'] for r in g.read(g.source.SOURCE,g.source.GRAPHS) if r['paired']})
        self.assertEqual(Counter(s.split('--')[0] for s in remaining),dict(main=22,kitchen=22,living=21,study=13))

    def test_exact_goals_not_matched_state(self):
        self.assertEqual(sum(j['same_layout'] for j in self.jobs),68)
        self.assertEqual(sum(j['twin_admitted'] for j in self.jobs),77)
        for j in self.jobs:
            other = self.old['jobs'][2*j['twin']]
            s,t = [g.bank.SCENES[r['scene']] for r in (j,other)]
            self.assertEqual(s.objects,t.objects)
            self.assertNotEqual(s.arena,t.arena)
            self.assertNotEqual(s.start(j['init'])['start_id'],t.start(other['init'])['start_id'])
            for goal in g.bank.ASSIGNMENTS:
                self.assertEqual(s.detail(goal),t.detail(goal))

    def test_reuse_not_dispatch(self):
        self.assertEqual(sum(len(j['reuse']) for j in self.jobs),32)
        self.assertFalse(self.jobs[0]['reuse'])
        expected = {j['keys'][k] for j in self.jobs for k in g.bank.ASSIGNMENTS if k not in j['reuse']}
        self.assertEqual(len(expected),436)
        self.assertTrue(expected.isdisjoint(j['key'] for j in self.old['jobs']))
        self.assertTrue(expected.isdisjoint(j['key'] for j in g.previous.locked()[0]['jobs']))

    def test_invalid_measurement(self):
        for k in (-1,78,False):
            with self.assertRaises(ValueError):
                g.inspect(k,None)
        for bad in ((0,78),(False,1),(1,77),(1,1)):
            with self.assertRaises(ValueError):
                g.bounds(*bad)
        with self.assertRaises(ValueError):
            g.report([])
        with self.assertRaises(ValueError):
            g.report([None]*78,[])
        self.assertEqual(list(g.bounds(0,1))+list(g.bounds(1,78)),list(range(78)))
