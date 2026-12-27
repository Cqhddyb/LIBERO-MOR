from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import plan174 as p
from run174 import authorize


class Roster(unittest.TestCase):
    def test_same_starts_different_model(self):
        plan,jobs,pairs,pin = p.locked()
        self.assertEqual(pin,'92dcf29312d6d6828a0e11a48ba97259ef35c170efdc1fbb639ed8beaf9a989e')
        self.assertEqual(len(pairs),89)
        parent,proof = p.reference()
        old = set()
        for i,(key,(trial,budget,witness)) in enumerate(jobs):
            self.assertEqual(p.ticket(i)['key'],key)
            self.assertEqual(parent['jobs'][2*proof['pairs'][i//6]]['scene'],trial.scene_id)
            self.assertEqual(budget,280 if i%6<4 else 560)
            self.assertEqual(witness['profile'],p.PROFILE)
            old.add(trial.key(budget=budget,**parent['identity']))
        self.assertEqual(len(old),534)
        self.assertTrue(old.isdisjoint(dict(jobs)))

    def test_shards(self):
        groups = [p.slots(i) for i in range(-1,8)]
        self.assertEqual([len(g) for g in groups],[6]+[66]*8)
        self.assertEqual(sorted(sum(groups,[])),list(range(534)))
        for group in groups:
            self.assertEqual(len({k//6 for k in group})*6,len(group))
        for k in (-2,8,True):
            with self.assertRaises(ValueError):
                p.slots(k)

    def test_unresolved_stops(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            self.assertEqual(authorize(root,-1,None),list(range(6)))
            with self.assertRaises(FileNotFoundError):
                authorize(root,0,'unverified')
            path = root/p.ticket(0)['key']
            path.mkdir()
            p.save(path/'attempt.json',p.ticket(0))
            with self.assertRaises(FileNotFoundError):
                authorize(root,-1,None)
            with self.assertRaises(ValueError):
                p.check(0,dict(ticket=p.ticket(1),result={},exclusive_at_end=True))
