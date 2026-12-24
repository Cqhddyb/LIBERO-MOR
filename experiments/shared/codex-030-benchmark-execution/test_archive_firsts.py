"""Frozen archive totals, projection invariants and event-subset parity."""
from pathlib import Path
import json
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import archive_firsts as audit


class ArchivedFirstsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.projection = audit.HERE / 'core_firsts.json'
        cls.report = audit.summarize(audit.a.read(cls.projection))

    def test_frozen_projection(self):
        self.assertEqual(audit.a.sha(self.projection), audit.PROJECTION_SHA)
        self.assertEqual(self.report, audit.a.read(audit.HERE / 'core_firsts_summary.json'))
        self.assertEqual((self.report['observed'], self.report['new_rollouts']), (5255, 0))
        self.assertEqual(audit.failure_counts(self.report['models'], 's0'), (1000, 337, 157, 113, 145))
        self.assertEqual(audit.failure_counts(self.report['models'], 'C2_rebind'), (720, 426, 52, 29, 27))

    def test_missing_or_imputed_nc(self):
        for name in ('intact_zero', 'smolvla'):
            doc = audit.a.read(self.projection)
            rows = doc['models'][name]['rows']
            if name == 'smolvla':
                rows.pop()
            else:
                rows[rows.index(None)] = rows[0]
            with self.assertRaises(ValueError):
                audit.summarize(doc)

    def test_event_intersections(self):
        for name, model in self.report['models'].items():
            for p in ('s0', 'C2_rebind'):
                c = model[p]
                if p == 'C2_rebind' and name == 'intact_zero':
                    self.assertEqual(c, {'status': 'NC'})
                    continue
                self.assertEqual(sum(sum(bucket.values()) for bucket in c['first_by_outcome'].values()), c['n'])
                self.assertLessEqual(c['strict20_then_terminal_loss'], c['strict_streak_then_terminal_loss'])
                self.assertLessEqual(c['strict_streak_then_terminal_loss'], c['n'] - c['strict']['k'])
            d = model['recovery']
            self.assertEqual(d['strict_given_confirmed']['k'],
                             d['strict_given_relift']['k'] + d['confirmed_strict_without_relift'])
            m = model['interruption']
            self.assertEqual(m['not_reached'] + m['reached_too_late'] + m['observed_after_interrupt'], 25)

    def test_public_projection_has_no_prompts_or_actions(self):
        models = json.loads(self.projection.read_bytes())['models']
        for record in models.values():
            self.assertEqual(set(record), {'rows', 'shards', 'shards_sha256'})
            self.assertEqual(len(record['rows']), 560)
            for v in record['rows']:
                if v is not None:
                    self.assertIn(len(v), (9, 12, 13))
                    self.assertTrue(all(x is None or type(x) in (int, bool) for x in v))
