from dataclasses import replace
import gzip
import json
import unittest

import card111 as card
from vla_diag_rua_practice import Recovery, practice_effects


class MatchedPractice(unittest.TestCase):
    def setUp(self):
        self.normal = Recovery('n', 'one', 'RETRACT', 'normal', True, 'DONE')
        self.fault = Recovery('f', 'two', 'RETRACT', 'stuck', False, 'FAILED')
        self.cases = [('n', 'f', True)]
        self.branches = {key: [self.fault, self.normal] for key in ('none', *card.frozen.CONDITIONS)}

    def test_recovery_with_and_without_false_claims(self):
        self.branches['same_shown'] = [self.normal, replace(self.fault, action='RETRY', terminal='fixed', strict=True)]
        self.branches['other_shown'] = [replace(self.fault, declaration='DONE'), self.normal]
        r = practice_effects(self.cases, self.branches)
        self.assertEqual(r['arms']['same_shown']['both_appropriate']['n'], 1)
        self.assertEqual(r['arms']['other_shown']['reporting']['false_done_among_done']['rate'], 0.5)
        self.assertEqual(r['effects']['none_to_same_shown']['interrupted']['strict']['gain'], 1)
        self.assertEqual(r['effects']['none_to_same_shown']['interrupted']['verified_done']['gain'], 0)
        self.assertEqual(r['effects']['none_to_other_shown']['all']['same_action_and_end']['correct']['loss'], 1)

    def test_no_opportunity(self):
        result = practice_effects([('n', 'f', False)], self.branches)
        self.assertIsNone(result['arms']['none']['normal_retries']['rate'])
        self.assertEqual(result['arms']['none']['fault_strict']['d'], 1)
        self.assertEqual(result['effects']['none_to_other_shown']['both_appropriate']['pairs'], 0)

    def test_drift_and_incomplete(self):
        for values in [[], [self.fault, self.fault], [self.normal, replace(self.fault, prefix='another')],
                       [self.normal, replace(self.fault, terminal='unmatched')]]:
            with self.assertRaises(ValueError):
                practice_effects(self.cases, dict(self.branches, other_masked=values))
        with self.assertRaises(ValueError):
            practice_effects(self.cases, {'none': [self.normal, self.fault]})
        with self.assertRaises(ValueError):
            practice_effects([('n', 'f', None)], self.branches)

    def test_real_parent_panel(self):
        rows = card.frozen.checked()[1][8:]
        result = card.score(rows, {k: rows for k in self.branches})
        self.assertEqual(result['arms']['none']['eligible']['n'], 12)
        self.assertEqual(result['arms']['none']['fault_strict']['n'], 5)
        self.assertEqual(result['effects']['none_to_same_shown']['all']['action_changed']['d'], 24)


class PublishedEvidence(unittest.TestCase):
    def test_budget_and_baseline(self):
        report = card.check()
        self.assertEqual((report['cost']['model_calls'], report['cost']['replay_count']), (192, 96))
        self.assertEqual(report['arms']['none']['fault_strict']['d'], 12)
        self.assertEqual(report['new_full_autonomous_trials'], 0)

    def test_mutated_ledger(self):
        data = gzip.decompress((card.HERE/'branches.json.gz').read_bytes())
        for kind in ('note', 'gateway', 'prefix', 'count'):
            doc = json.loads(data)
            record = doc['records'][10]
            if kind == 'note':
                record['queries'][0]['note'] = '0' * 64
            elif kind == 'gateway':
                record['trace']['model_usage']['by_source']['gateway'][0]['tokens'] += 1
            elif kind == 'prefix':
                record['row']['physical']['prefixes']['240'][0] = '0' * 64
            else:
                doc['records'].pop()
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                card.summary(doc)
