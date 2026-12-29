from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import card271 as card
import independent271 as other
from card271 import api

A, B = '3'*560, '0'*280+'3'*280


class Cache(unittest.TestCase):
    def compare(self, *pairs):
        result = api.summarize(api.trace(*pair) for pair in pairs)
        self.assertEqual(result,other.recount(pairs))
        return result

    def test_hidden_loss(self):
        result = self.compare((A[:280]+'1'*280,B))
        self.assertEqual(result['lost_without_finger'],1)
        self.assertEqual(result['missing_conditions'],{'direct_contact':1})
        self.assertEqual(result['first_bad_offsets'],{'1':1})
        self.assertTrue(all(v['fp']==1 for v in result['rules'].values()))

    def test_recovery(self):
        result = self.compare((A[:549]+'4'+'3'*10,B))
        self.assertEqual(result['recovered'],1)
        self.assertEqual(result['missing_conditions'],{'predicate+direct_contact+release':1})
        self.assertEqual(result['synchronized'],1)
        self.assertEqual(result['first_bad_offsets'],{'270':1})

    def test_return_touch_only_refresh(self):
        x = self.compare((A[:-1]+'7',B))
        self.assertEqual(x['rules']['refresh_if_touched']['tn'],1)
        self.assertEqual(x['rules']['remember_return']['fp'],1)
        self.assertIsNone(x['rules']['refresh_if_touched']['false_share'])

    def test_no_opportunity_or_empty_panel(self):
        x = self.compare((B,B))
        self.assertEqual(x['late_first'],1)
        self.assertIsNone(x['invalidation_share'])
        self.assertEqual(x['rules']['remember_return']['fn'],1)
        with self.assertRaises(ValueError):
            api.summarize([])

    def test_interval_not_straddling(self):
        for a,b in [('0'*271+'3'*289,B),(A,'3'*289+'0'*271)]:
            self.assertEqual(self.compare((a,b))['rules']['latch_any_window']['accepted'],0)
        x = self.compare(('3'*10+'0'*550,'0'*550+'3'*10))
        self.assertEqual(x['rules']['latch_any_window']['fp'],1)
        self.assertEqual(x['rules']['remember_return']['tn'],1)

    def test_robust_order(self):
        spec,rows = api.paired.demo()
        pin = api.paired.digest(spec)
        x = api.score(spec,pin,rows)
        self.assertEqual(x,api.score(spec,pin,rows[::-1]))
        self.assertEqual(x['by_order']['sentence']['lost'],1)
        self.assertEqual(x['by_order']['reverse']['uninterrupted'],1)
        self.assertIsNone(x['strict_score'])
        for changed in [rows[:1],rows[:1]*2,[rows[0],dict(rows[1],return_tick=279)],
                        [dict(rows[0],motion=rows[1]['motion']),rows[1]]]:
            with self.assertRaises(ValueError):
                api.score(spec,pin,changed)
        swap = deepcopy(spec)
        swap['cases'][0]['targets'].reverse()
        with self.assertRaises(ValueError):
            api.score(swap,pin,rows)

    def test_reject_unobserved(self):
        for x in ['','0'*559,'0'*561,'8'*560,None,True,[3]*560]:
            with self.assertRaises(ValueError):
                api.trace(x,B)

    def test_archive(self):
        self.assertEqual(other.verify(),other.FIRST)
        self.assertEqual(card.split(),card.read(card.HERE/'first.json')['split'])
