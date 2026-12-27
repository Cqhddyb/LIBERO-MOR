from copy import deepcopy
import json
import unittest

import history_card as h


class Recount(unittest.TestCase):
    def test_direction_is_semantic_not_collection_order(self):
        example = [dict(original='correction',keep=dict(normal='RETRACT',fault='RETRY'),
                        correction=dict(normal='INVALID',fault='RETRACT'))]
        p = h.panel(example)
        self.assertEqual(p['keep']['both_correct']['n'],1)
        self.assertEqual(p['correction']['both_correct']['n'],0)
        self.assertEqual(p['changes']['fault']['keep_to_correction'],{'RETRY->RETRACT':1})
        self.assertEqual(p['correction']['normal']['INVALID'],1)
        self.assertIsNone(h.panel([])['changes']['normal']['changed']['rate'])

    def test_committed_summary(self):
        result = h.check()
        self.assertEqual((result['fresh_calls'],result['reused_source_answers'],result['added_physical_trials']),
                         (36,36,0))
        self.assertEqual([p['pairs'] for p in [result['panels'][k] for k in
                          ('combined','development','other_starts','original_keep','original_correction')]],
                         [18,2,16,9,9])
        for sub in result['panels'].values():
            for side in h.SIDES:
                for arm in h.ARMS:
                    self.assertEqual(sum(sub[arm][side].values()),sub['pairs'])
                self.assertEqual(sum(sub['changes'][side]['keep_to_correction'].values()),sub['pairs'])

    def test_incomplete_or_tampered(self):
        ledger = json.loads((h.HERE/'decisions.json').read_bytes())
        for what in ['missing','usage','prompt','query','identity']:
            bad = deepcopy(ledger)
            key = next(iter(bad['calls']))
            call = bad['calls'][key]
            if what=='missing':
                bad['calls'].pop(key)
            if what=='usage':
                call['usage']['tokens'] += 1
            if what=='prompt':
                call['prompt']='f'*64
            if what=='query':
                call['reply']['query']='a'*64
            if what=='identity':
                call['manifest']='d'*64
            with self.subTest(tamper=what),self.assertRaises(ValueError):
                h.verify(bad)
