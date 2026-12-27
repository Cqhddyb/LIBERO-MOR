from copy import deepcopy
import json
import unittest

import terminal_card as t


class Scoring(unittest.TestCase):
    def test_no_positive_and_unscored(self):
        r=t.completion([(False,'FAILED'),(False,'INVALID')])
        self.assertIsNone(r['done_if_positive']['rate'])
        self.assertIsNone(r['false_done_among_done']['rate'])
        self.assertEqual(r['correct_declaration'],t.fraction(1,2))
        self.assertEqual(r['invalid_negative'],1)
        for case in [(None,'FAILED'),(0,'DONE'),(False,'NA')]:
            with self.assertRaises(ValueError):
                t.completion([case])

    def test_wrong_direction_and_invalid(self):
        p=t.contrast([((False,'DONE'),(True,'FAILED')),((False,'FAILED'),(True,'INVALID')),
                      ((True,'DONE'),(False,'FAILED')),((False,'FAILED'),(False,'FAILED'))])
        self.assertEqual(p['flipped']['both_correct'],t.fraction(1,3))
        self.assertEqual(p['flipped']['changed_if_legal'],t.fraction(2,2))
        self.assertEqual(p['unchanged']['both_correct'],t.fraction(1,1))
        self.assertIsNone(t.contrast([])['flipped']['both_correct']['rate'])

    def test_public_ledger(self):
        x=t.check()
        self.assertEqual((x['fresh_calls'],x['reused_online_answers'],x['added_physical_trials']),(80,40,0))
        p=x['panels']['combined']
        self.assertEqual(p['questions']['original']['verified_done'],t.fraction(4,40))
        for name,arm in p['goal_contrasts'].items():
            self.assertEqual(arm['flipped']['pairs']+arm['unchanged']['pairs'],40)
            self.assertEqual(p['questions'][name]['opportunities'],40)

    def test_refuse_edited_calls(self):
        ledger=json.loads((t.HERE/'decisions.json').read_bytes())
        for kind in ('omitted','query','usage','answer','worker','input'):
            doc=deepcopy(ledger)
            key=next(iter(doc['calls']))
            a=doc['calls'][key]
            if kind=='omitted': doc['calls'].pop(key)
            if kind=='query': a['reply']['query']='0'*64
            if kind=='usage': a['usage']['tokens']+=3
            if kind=='answer': a['reply']['choice']='DONE' if a['reply']['choice']!='DONE' else 'FAILED'
            if kind=='worker': a['manifest']='e'*64
            if kind=='input': doc['input_sha256']='0'*64
            with self.subTest(kind=kind),self.assertRaises(ValueError):
                t.verify(doc)
