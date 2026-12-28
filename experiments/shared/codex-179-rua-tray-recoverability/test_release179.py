import unittest

import source179  # load the benchmark package path
from vla_diag_rua_rescue import Pair, Choice, Result, score_registered


class Release(unittest.TestCase):
    def setUp(self):
        yes = Result(True,True,False)
        no = Result(False,False,False)
        self.clean = Choice(yes,yes,'delegate',yes)
        self.missed = Choice(yes,no,'delegate',no)
        self.retried = Choice(yes,no,'direct',yes)
        self.wrong = Choice(no,no,'direct',no)
        self.pairs = [Pair('x',True,self.clean,self.missed),Pair('y',True,self.clean,self.retried),
                      Pair('z',False,self.wrong,self.wrong)]

    def test_forcing_a_single_action_is_not_feedback(self):
        c = score_registered('xyz',reversed(self.pairs))
        self.assertEqual(c['appropriate_both']['n'],1)
        self.assertEqual(c['always_direct_appropriate_both']['n'],0)
        self.assertEqual(c['scheduled']['both_strict']['direct']['n'],2)
        self.assertEqual(c['scheduled']['both_strict']['observed']['n'],1)
        self.assertEqual(c['scheduled']['normal']['outcome_types']['neither'],1)
        self.assertEqual(c['opportunities']['normal']['outcome_types']['both'],2)
        p = c['opportunities']['interrupted']
        self.assertEqual(p['observed_to_opposite']['strict'],dict(gain=1,loss=1,pairs=2,neither=0,both=0))
        self.assertEqual(p['observed_to_fixed']['direct']['loss'],0)
        self.assertEqual(p['observed_to_fixed']['delegate']['loss'],1)

    def test_no_missing_or_duplicate(self):
        for keys in ('','xxz','xy','xyzw'):
            with self.assertRaises(ValueError):
                score_registered(keys,self.pairs)
        with self.assertRaises(ValueError):
            score_registered('xyz',self.pairs+self.pairs)

    def test_invalid_is_not_an_opposite(self):
        x = Choice(self.clean.direct,self.clean.delegate,'invalid',self.wrong.observed)
        c = score_registered(['a'],[Pair('a',False,x,x)])
        self.assertIsNone(c['opportunities']['both_strict']['direct']['rate'])
        self.assertEqual(c['scheduled']['all']['observed_to_opposite']['strict']['pairs'],0)
        self.assertEqual(c['scheduled']['all']['observed_to_fixed']['direct']['gain'],2)


    def test_complete_export(self):
        from dataclasses import asdict
        from vla_diag_rua_rescue import evaluate
        doc = dict(registered=list('xyz'),pairs=[asdict(p) for p in self.pairs])
        self.assertEqual(evaluate(doc),score_registered('xyz',self.pairs))
        doc['pairs'][0]['interrupted']['observed']['strict'] = True
        with self.assertRaises(ValueError):
            evaluate(doc)
