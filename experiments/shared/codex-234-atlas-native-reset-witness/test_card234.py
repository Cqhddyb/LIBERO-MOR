import copy
from pathlib import Path
import tempfile
import unittest

import card234 as c


class ControlEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = c.read_part(0)

    def test_complete_pairs_even_with_noncontiguous_pilot(self):
        rows = c.load([c.independent.PILOT])
        self.assertEqual(sorted(rows), [0,1,84,85,174,175,260,261])
        self.assertTrue(all(c.details(i,r)['witnessed'] == 1 for i,r in rows.items()))
        with self.assertRaises(ValueError):
            c.summarize(rows, {}, None)
        with self.assertRaises(ValueError):
            c.load(['0'*64])

    def test_no_backfill_and_no_crossed_replay(self):
        a,b = self.rows[:2]
        for bad in [dict(a, replay=b['replay']), dict(a, ticket=b['ticket']), dict(a, trace='0'*64),
                    dict(a, end='1'*64), dict(a, ticket=dict(a['ticket'],key=c.run.job(0)['old']))]:
            with self.assertRaises(ValueError):
                c.details(0, bad)
            with self.assertRaises(ValueError):
                c.independent.independently(c.run.job(0), 0, bad)

    def test_unsupported_placement_is_not_a_witness(self):
        a = copy.deepcopy(self.rows[0])
        a['physical']['window'][0] = '3'*9+'1'
        a['replay'] = c.sha(c.encode(a['physical']))
        score = c.details(0, a)
        self.assertEqual((score['strict'],score['both_supported'],score['witnessed']), (1,0,0))
        self.assertFalse(c.independent.independently(c.run.job(0),0,a))

    def test_followup_not_observed_vs_failed_and_late_loss(self):
        a = copy.deepcopy(self.rows[0])
        for value, flags in [(None,(1,0,0)), (False,(0,1,0)), (True,(0,0,1))]:
            a['physical'].update(contact=True,strict=False,strict20=value)
            a['replay'] = c.sha(c.encode(a['physical']))
            score = c.details(0, a)
            self.assertEqual((score['no_follow_up'], score['failed_follow_up'],
                              score['strict20_then_not_strict']), flags)
            self.assertFalse(score['witnessed'])

    def test_no_partial_publication_or_overwrite(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/'card.json'
            doc = dict(verified=8, summary=None)
            with self.assertRaises(ValueError):
                c.publish(doc, path, True)
            self.assertFalse(path.exists())
            path.write_bytes(b'{}\n')
            with self.assertRaises(ValueError):
                c.publish(doc, path)
            self.assertEqual(path.read_bytes(),b'{}\n')

    def test_recount(self):
        report = c.card()
        if report['verified'] < report['registered']:
            self.assertIsNone(report['summary'])
        else:
            summary = report['summary']
            total = summary['total']
            self.assertEqual(total['witnessed'] + len(summary['unconfirmed']), 330)
            self.assertEqual(total['followed']+total['no_follow_up'],330)
            self.assertEqual(total['followed'],total['strict20']+total['failed_follow_up'])
            pairs = summary['pairs']['total']
            self.assertEqual(pairs['both']*2 + pairs['one'], total['witnessed'])
            self.assertEqual(pairs['both'] + pairs['one'] + pairs['none'],165)
            for groups in summary['by_axis'].values():
                for key,value in total.items():
                    self.assertEqual(sum(row[key] for row in groups.values()), value)
        c.publish(report, c.HERE/'card.json')
