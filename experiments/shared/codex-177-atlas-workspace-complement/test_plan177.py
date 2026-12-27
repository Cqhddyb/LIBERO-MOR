"""Admission and no-repeat checks without the model or simulator."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import plan177 as p
import run177 as runner


class Admission(unittest.TestCase):
    def test_complete_group_sharding(self):
        plan,pairs,pin = p.locked()
        self.assertEqual(pin,'01e20a3d977b6db4171d1096026f8776dbfda5f5e647ac1055d24772c2e59fae')
        self.assertEqual(len(pairs),len(plan['admitted']))
        self.assertEqual(len(pairs)+len(plan['rejected']),78)
        self.assertEqual(p.slots(-1),list(range(6)))
        self.assertEqual(sorted(i for s in range(-1,p.SHARDS) for i in p.slots(s)),list(range(len(plan['jobs']))))
        self.assertLessEqual(max(plan['budgets'])-min(plan['budgets']),2240)
        jobs = p.gate.locked()[0]['jobs']
        for k,j in enumerate(jobs):
            new = [r for r in plan['jobs'] if r['pair']==k]
            if k in pairs:
                self.assertEqual(len(set(x['shard'] for x in new)),1)
                self.assertEqual({x['goal'] for x in new},set(p.bank.ASSIGNMENTS)-set(j['reuse']))
            else:
                self.assertEqual(new,[])
                self.assertIn(j['scene'],plan['rejected'])

    def test_two_durations_no_reused_slot(self):
        previous = p.gate.previous
        plan = p.locked()[0]
        old = {j['key'] for j in previous.locked()[0]['jobs']}
        old.update(previous.old_keys(plan['identity'])[0])
        old.update(j['key'] for j in previous.reference()[0]['jobs'])
        for i,j in enumerate(plan['jobs']):
            t,row,proof = p.branch(i)
            self.assertNotIn(row['key'],old)
            self.assertEqual(row['key'],p.ticket(i)['key'])
            self.assertEqual(row['budget'],560 if '-' in t.goal else 280)
            self.assertEqual(len(range(1,row['budget']+1,12)),47 if '-' in t.goal else 24)
            self.assertFalse(p.admission.reasons(t.scene,t.init,proof))

    def test_reject_missing_or_mismatched_attempt(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(runner.authorize(root,-1,None),list(range(6)))
            with self.assertRaises(FileNotFoundError):
                runner.authorize(root,0,'no pilot')
            leaf = root/p.ticket(0)['key']
            leaf.mkdir()
            p.save(leaf/'attempt.json',p.ticket(0))
            with self.assertRaises(FileNotFoundError):
                runner.authorize(root,-1,None)
            with self.assertRaises(ValueError):
                p.check(0,dict(ticket=p.ticket(1),result={},exclusive_at_end=True))
            with self.assertRaises(ValueError):
                p.check(0,dict(ticket=p.ticket(0),result={},exclusive_at_end=False))

    def test_failed_camera_or_reset_gate(self):
        t,_,pair = p.branch(0)
        for k,v in [('pixels',[1]*5),('trace','0'*64),('samples',1)]:
            candidate = deepcopy(pair)
            candidate['gpu'][1][k] = v
            self.assertTrue(p.admission.reasons(t.scene,t.init,candidate))
        with self.assertRaises(ValueError):
            p.layer('cpu','1'*64)
        for k in (-2,p.SHARDS,False):
            with self.assertRaises(ValueError):
                p.slots(k)
