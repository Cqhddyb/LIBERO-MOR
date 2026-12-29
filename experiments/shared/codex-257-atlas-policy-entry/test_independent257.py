from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import independent257 as a
import vla_diag_atlas_native_kit as kit


class TestIndependent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as name:
            root = Path(name)
            for path, raw in kit.published('pilot')[1].items():
                target = root/path
                target.parent.mkdir(exist_ok=True)
                target.write_bytes(raw)
            cls.records = a.kit_records(root, a.KIT)
            (root/'0005/episode.bddl').write_bytes(b'changed')
            with cls().assertRaisesRegex(ValueError, 'kit digest'):
                a.kit_records(root, a.KIT)
        cls.rows = a.receipts()

    def test_evidence_and_negative_gap(self):
        report = a.verify(self.records, self.rows)
        self.assertEqual(report['ledger'], a.LEDGER)
        self.assertIsNone(report['score'])
        self.assertEqual((12, 672, 6720), (report['negative_gaps_with_wait'], report['policy_calls'], report['replayed_ticks']))
        self.assertEqual(report['total_seconds'], dict(sim_s=336., wall_s=303.798131, blocked_s=185.792246,
                                                       wall_minus_sim_s=-32.201869))

    def test_missing_duplicate_swapped(self):
        for bad in (self.rows[1:], self.rows[:-1]+self.rows[:1], self.rows[1::-1]+self.rows[2:]):
            with self.assertRaises(ValueError):
                a.verify(self.records, bad)

    def test_reset_and_wire_are_separate_checks(self):
        for path in (('actual', 'rgb'), ('transport', 'wire_views')):
            bad = deepcopy(self.rows)
            bad[1][path[0]][path[1]]['agentview'] = '7'*64
            with self.assertRaises(ValueError):
                a.verify(self.records, bad)

    def test_actions_replay_packet_and_schedule(self):
        for key in ('actions','packets','replay','query_ticks'):
            bad = deepcopy(self.rows)
            q = bad[2]
            if key == 'actions':
                q['transport']['actions'] = 'f'*64
            if key == 'packets':
                q['transport']['packets'].pop()
            if key == 'replay':
                q['result']['replay'] = '0'*64
            if key == 'query_ticks':
                q['result']['online']['query_ticks'][0] = True
            with self.assertRaises(ValueError):
                a.verify(self.records, bad)

    def test_invalid_wait_or_clamped_signed_gap(self):
        for key,value in [('blocked_s', 0.), ('request_union_s', 3.), ('wall_minus_sim_s', 0.),
                          ('wall_s', 0.), ('complete_calls', 55), ('sim_per_wall', False)]:
            bad = deepcopy(self.rows)
            bad[0]['result']['online']['clock']['full'][key] = value
            with self.assertRaisesRegex(ValueError, 'clock'):
                a.verify(self.records, bad)

    def test_rehashed_physics_still_requires_consistency(self):
        for path in (('terminal','strict'), ('quality','tolerant'), ('collateral','minimal_effect')):
            bad = deepcopy(self.rows)
            r = bad[0]['result']
            p = r['physical']['process'][path[0]]
            p[path[1]] = not p[path[1]]
            r['replay'] = a.pin(r['physical'])
            with self.assertRaises(ValueError):
                a.verify(self.records, bad)

    def test_wrong_policy_or_prompt(self):
        records = deepcopy(self.records)
        next(iter(records.values()))['task']['instruction'] += ' now'
        with self.assertRaisesRegex(ValueError, 'unregistered'):
            a.verify(records, self.rows)


if __name__ == '__main__':
    unittest.main()
