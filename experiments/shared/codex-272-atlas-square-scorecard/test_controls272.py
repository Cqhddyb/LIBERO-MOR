from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import controls272 as c
from controls272 import audit, digest


class Contrast(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.roster = c.roster()
        cls.rows = [c.row(e,'split_only') for e in cls.roster['entries']]
        cls.panels = c.demo()['results']

    def score(self,rows):
        return audit.score(self.roster,digest(self.roster),rows,self.rows[0]['protocol'])

    def test_equal_score(self):
        x,y = self.panels['split_only'],self.panels['two_starts']
        self.assertEqual(x['strict_rate'],y['strict_rate'])
        self.assertEqual((x['strict'],x['any_success'],x['all_four']),(8,4,0))
        self.assertEqual((y['strict'],y['any_success'],y['all_four']),(8,2,2))
        self.assertEqual(x['changes']['A']['follow_and_preserve'],0)
        self.assertEqual(y['changes']['A']['follow_and_preserve'],4)
        self.assertIsNone(x['official_policy_score'])
        self.assertEqual(x,self.score(self.rows[::-1]))

    def test_constant(self):
        x = self.panels['constant']
        self.assertEqual(x['strict'],4)
        self.assertEqual(x['changes']['A']['same_tray'],8)
        self.assertEqual(x['changes']['B']['same_basket'],8)
        for k in 'AB':
            self.assertEqual(x['changes'][k]['fixed_correct'],4)

    def test_unresolved_not_reverse(self):
        x = self.panels['incomplete']['changes']
        self.assertEqual(x['A']['unresolved'],8)
        self.assertEqual(x['A']['reverse'],0)
        self.assertEqual(x['B']['follows'],8)
        self.assertEqual(x['B']['fixed_correct'],0)

    def test_local_vs_global(self):
        rows = deepcopy(self.rows)
        rows[1]['fingers']['cup'] = '0'*559+'1'
        current = self.score(rows)
        self.assertEqual(current['strict'],7)
        self.assertEqual(audit.endpoint('ap-br',rows[1]['atoms'],rows[1]['fingers']),(False,['p','r']))
        rows[1]['atoms']['ar'] = '0'*559+'1'
        self.assertIsNone(audit.endpoint('ap-br',rows[1]['atoms'],rows[1]['fingers'])[1][0])

    def test_mismatches(self):
        for k,v in [('front',self.rows[4]['front']),('wrist',self.rows[0]['front']),('reset',self.rows[4]['reset']),
                    ('protocol','0'*64),('request',self.rows[1]['request']),('outcome',True)]:
            with self.assertRaises(ValueError):
                self.score([dict(self.rows[0],**{k:v}),*self.rows[1:]])
        for v in ['','0'*559,'4'*560,None,0]:
            with self.assertRaises(ValueError):
                self.score([dict(self.rows[0],atoms=dict(self.rows[0]['atoms'],ar=v)),*self.rows[1:]])
        with self.assertRaises(ValueError):
            self.score(self.rows[:-1])

    def test_manifest(self):
        for name,value in [('path','../slot-000/ap-bp'),('witness',self.roster['entries'][1]['witness']),
                           ('goal','ap-br'),('slot',False),('reset','0'*64)]:
            doc = deepcopy(self.roster)
            doc['entries'][0][name] = value
            with self.assertRaises(ValueError):
                audit.index(doc,digest(doc))
        with self.assertRaises(ValueError):
            audit.index(self.roster,'0'*64)
