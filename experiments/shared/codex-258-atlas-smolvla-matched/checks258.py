"""Run with paths to the original pilot and full Native kits. No GPU or simulation."""
from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run258 as r
from run258 import s, pin


class TestSchedule(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records, cls.plan = r.locked(PILOT, FULL)
        cls.used = [j['ticket']['key'] for j in cls.plan['protected']]

    def test_kit_alignment(self):
        self.assertEqual([q['index'] for q in self.plan['protected']], [0,1,84,85,174,175,260,261,330,331,334,335])
        keys = self.used.copy()
        for i in s.PARTS:
            tasks = s.available(self.plan,i,keys)['tickets']
            self.assertEqual(len(tasks), 20 if i < 19 else 18)
            keys.extend(t['key'] for t in tasks)
        self.assertEqual(len(set(keys)), 410)

    def test_all_compiled(self):
        self.assertEqual(r.preflight(self.records, self.plan)['grants'],
                         '265878c62cbbeafe107e953beebf18e2a398b952a343e0d67ae883ca844c86ba')

    def test_collision_and_missing_history(self):
        for keys in ([], self.used[:-1], self.used*2, self.used+[self.plan['blocks'][0][-1]['key']]):
            with self.assertRaises(ValueError):
                s.available(self.plan, 0, keys)

    def test_unissued_is_not_failure(self):
        with TemporaryDirectory() as t:
            result = s.progress(PILOT,FULL,Path(t))
            self.assertFalse(result['can_issue'])
            self.assertIsNone(result['score'])
            self.assertEqual(result['missing_receipts'],398)
        with self.assertRaises(ValueError):
            s.recount(self.records,self.plan,0,s.prior.receipts())

    def test_replay_is_not_a_fresh_request(self):
        plan = deepcopy(self.plan)
        plan['blocks'][-1][0]['key'] = self.used[1]
        with self.assertRaises(ValueError):
            s.block(plan,0)
        for part in (-1,20,False):
            with self.assertRaises(ValueError):
                s.block(self.plan,part)

    def test_wrong_prompt_or_prior_membership(self):
        data = deepcopy(self.records)
        pilot = s.kit_records(PILOT,s.prior.KIT)
        data[list(data)[2]]['task']['instruction'] += '!'
        with self.assertRaises(ValueError):
            s.assemble(pilot,data)
        data = deepcopy(self.records)
        data[list(data)[330]]['expected']['rgb']['agentview'] = '0'*64
        with self.assertRaises(ValueError):
            s.assemble(pilot,data)

    def test_external_authorization(self):
        job = r.assignment(self.plan,0)
        with TemporaryDirectory() as t:
            grant = Path(t)/'fixture'
            with self.assertRaises(ValueError):
                r.release(job,0,grant,pin(job))
            grant.write_bytes(r.encode(job)+b'\n')
            r.release(job,0,grant,pin(job))
            for candidate,part in [(job,1),(r.assignment(self.plan,1),1)]:
                with self.assertRaises(ValueError):
                    r.release(candidate,part,grant,pin(candidate))
            with self.assertRaises(ValueError):
                r.release(job,0,grant,'f'*64)

    def test_wrong_layer(self):
        ticket = self.plan['blocks'][-1][-1]
        rec = deepcopy(self.records[ticket['request']])
        rec['task']['seed'] += 1
        with self.assertRaises(ValueError):
            r.trial(rec,ticket)


if __name__ == '__main__':
    PILOT,FULL = map(Path,sys.argv[1:])
    unittest.main(argv=sys.argv[:1])
