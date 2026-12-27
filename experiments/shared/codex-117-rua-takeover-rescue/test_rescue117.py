import unittest

import card117 as card
from vla_diag_rua_rescue import Choice, Pair, Result, score

OK = Result(True,True,False)
MISS = Result(False,False,False)


class Semantics(unittest.TestCase):
    def test_constant_strategy_is_not_a_two_sided_response(self):
        n = Choice(OK,OK,'direct',OK)
        f = Choice(OK,MISS,'direct',OK)
        p = score([Pair('a',True,n,f)])
        self.assertEqual(p['scheduled']['all']['results']['observed']['strict']['n'],2)
        self.assertEqual(p['appropriate_both']['n'],0)
        self.assertIsNone(p['scheduled']['all']['switch_rescues_per_failure']['rate'])
        other = score([Pair('b',True,Choice(OK,OK,'delegate',OK),f)])
        self.assertEqual(other['appropriate_both']['rate'],1.)

    def test_missed_control_and_both_failed(self):
        n = Choice(MISS,MISS,'direct',MISS)
        f = Choice(OK,MISS,'delegate',MISS)
        p = score([Pair('x',False,n,f)])
        self.assertEqual(p['scheduled']['all']['switch_rescues_per_failure']['rate'],.5)
        self.assertIsNone(p['opportunities']['interrupted']['results']['direct']['strict']['rate'])
        self.assertIsNone(p['appropriate_both']['rate'])
        self.assertEqual(p['scheduled']['all']['outcome_types']['neither'],1)

    def test_invalid_action_not_a_missed_selection(self):
        a = Choice(OK,OK,'invalid',MISS)
        p = score([Pair('x',True,a,a)])
        self.assertEqual(p['scheduled']['all']['invalid_failures_with_successful_option'],2)
        self.assertEqual(p['scheduled']['all']['switch_rescues_per_failure']['n'],0)

    def test_missing_contradictory_or_duplicate(self):
        c = Choice(OK,MISS,'delegate',MISS)
        p = Pair('a',True,c,c)
        for action in (lambda:score([p,p]),lambda:Result(None,False,False),
                       lambda:Choice(OK,MISS,'direct',MISS),lambda:Pair('x',None,c,c)):
            with self.assertRaises(ValueError):
                action()

    def test_motion_key(self):
        row = dict(init=0,tools=['PUDDING','BASKET'],fault=True,prefixes={'240':['a','b']})
        h = card.run.key(row,'direct')
        self.assertEqual(h,card.run.key(dict(row,goal='ar'),'direct'))
        self.assertNotEqual(h,card.run.key(dict(row,fault=False),'direct'))
        self.assertNotEqual(h,card.run.key(row,'delegate'))
        self.assertNotEqual(h,card.run.key(dict(row,tools=['CHEESE','BASKET']),'direct'))
