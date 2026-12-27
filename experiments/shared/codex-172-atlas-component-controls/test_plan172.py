from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import plan172 as p
from run172 import authorize


class Roster(unittest.TestCase):
    def test_no_old_keys(self):
        plan,proof,pin=p.locked()
        self.assertEqual(pin,'8bd82df00fe0fe1c51d4e722e84d0bb4a98653da7ecedb237630f43b4be659c5')
        old,dual = p.old_keys(plan['identity'])
        self.assertTrue(old.isdisjoint(j['key'] for j in plan['jobs']))
        self.assertEqual(len({j['dual_key'] for j in plan['jobs']}),158)
        self.assertEqual({j['pair'] for j in plan['jobs']}|set(plan['reused_pairs']),set(proof['pairs']))

    def test_same_physical_starts_and_commands(self):
        parent,_ = p.reference()
        for i in range(0,316,4):
            group=[p.branch(i+j) for j in range(4)]
            self.assertEqual({t.goal for t,_,_ in group},set(p.base.sim.ATOMS))
            self.assertEqual(len({j['proof'] for _,j,_ in group}),1)
            for a,b in (group[:2],group[2:]):
                source=parent['jobs'][a[1]['dual_slot']]
                self.assertEqual(source['goal'],a[0].goal+'-'+b[0].goal)
                for t,meta,row in (a,b):
                    self.assertEqual((meta['dual_key'],t.scene_id,t.init),(source['key'],source['scene'],source['init']))
                    self.assertFalse(p.admission.reasons(t.scene,t.init,row))

    def test_shards_do_not_split_starts(self):
        assignments=[p.slots(k) for k in range(-1,6)]
        self.assertEqual([len(v) for v in assignments],[4]+[52]*6)
        self.assertEqual(sorted(sum(assignments,[])),list(range(316)))
        for group in assignments:
            self.assertEqual(len({i//4 for i in group})*4,len(group))
        for k in (6,-2,True):
            with self.assertRaises(ValueError):
                p.slots(k)

    def test_no_unverified_restarts(self):
        with TemporaryDirectory() as td:
            root=Path(td)
            self.assertEqual(authorize(root,-1,None),list(range(4)))
            with self.assertRaises(FileNotFoundError):
                authorize(root,0,'unverified')
            path=root/p.ticket(0)['key']
            path.mkdir()
            p.save(path/'attempt.json',p.ticket(0))
            with self.assertRaises(FileNotFoundError):
                authorize(root,-1,None)
            with self.assertRaises(ValueError):
                p.check(0,dict(ticket=p.ticket(1),result={},exclusive_at_end=True))
