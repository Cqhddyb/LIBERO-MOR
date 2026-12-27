from dataclasses import replace
import unittest

import card107 as card
from vla_diag_rua_recovery import Recovery, compare, transitions


class Pairing(unittest.TestCase):
    def setUp(self):
        self.a = Recovery('a','p','RETRACT','end',True,'FAILED')
        self.b = Recovery('b','q','RETRACT','e',False,'FAILED')

    def test_distinguish_recovery_from_reporting(self):
        rows = compare([self.a,self.b],[replace(self.b,action='RETRY',terminal='new',strict=True,declaration='DONE'),
                                       replace(self.a,declaration='DONE')])
        self.assertEqual(rows['action_changed']['n'],1)
        self.assertEqual(rows['strict']['gain'],1)
        self.assertEqual(rows['verified_done']['gain'],2)
        self.assertEqual(rows['same_action_and_end']['changed']['d'],1)
        self.assertEqual(rows['same_action_and_end']['correct']['gain'],1)

    def test_invalid_is_not_an_action_or_a_correct_negative(self):
        invalid = compare([self.a],[replace(self.a,action='INVALID')])
        self.assertIsNone(invalid['action_changed']['rate'])
        invalid = compare([self.b],[replace(self.b,declaration='INVALID')])['same_action_and_end']
        self.assertIsNone(invalid['changed']['rate'])
        self.assertEqual(invalid['correct']['loss'],1)
        self.assertEqual(invalid['after']['invalid_negative'],1)

    def test_drift_fails(self):
        for branch in ([],[self.a,self.a],[self.b],[replace(self.a,prefix='changed')],
                       [replace(self.a,terminal='new')],[replace(self.a,strict=False)]):
            with self.assertRaises(ValueError):
                compare([self.a],branch)
        with self.assertRaises(ValueError):
            transitions([(False,None)])

    def test_parent_agreement_and_no_note_comparison(self):
        _,exam = card.frozen.checked()
        panel = card.panel(exam)
        self.assertEqual(panel['reporting']['verified_done']['n'],4)
        self.assertEqual(panel['recovery']['appropriate_both']['n'],4)
        comparison = card.comparisons(exam,exam,exam)
        self.assertEqual(comparison['appropriate_both']['pairs'],16)
        self.assertEqual(comparison['all']['same_action_and_end']['pairs'],32)
        self.assertEqual(comparison['all']['action_changed']['n'],0)
