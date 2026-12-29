"""Negative cases for the public readback. This file requires only the standard library."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import card279 as card
import independent279 as independent
from card279 import audit


class Controls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan,cls.base,cls.actions,cls.rows = audit.evidence()
        cls.job = next(j for j in cls.plan['paths'] if j.get('key')==cls.plan['order'][0])
        cls.goal = audit.old.roster()[cls.job['row']][0]

    def test_wrong_grant(self):
        for path,value in [('stale_refused',False),('direct',0),('skill',True)]:
            edited = deepcopy(self.rows[0])
            edited['host'][path] = value
            with self.assertRaises(ValueError):
                audit.one(0,self.job,edited,self.base[self.job['row']],self.goal)

    def test_early_state_or_wrong_tape(self):
        for path,value in [('prefix','a'*64),('first_state_change',self.job['trigger']),('replay','a'*64)]:
            with self.assertRaises(ValueError):
                audit.one(0,self.job,{**self.rows[0],path:value},self.base[self.job['row']],self.goal)
        with self.assertRaises(ValueError):
            audit.one(0,self.job,self.rows[1],self.base[self.job['row']],self.goal)

    def test_slots_are_not_interchangeable(self):
        entries = audit.old.roster()
        entries[0],entries[1] = entries[1],entries[0]
        with self.assertRaises(ValueError):
            audit.bind(self.plan,entries,self.base)

    def test_timing(self):
        pairs = [(None,None),(None,10),(6,None),(16,17),(17,16),(17,17)]
        self.assertEqual([card.relation(*x) for x in pairs],
                         ['neither','strict_only','opening_only','opening_first','strict_first','same_tick'])
        self.assertIsNone(card.describe([])['strict20'])

    def test_followup_is_conditional(self):
        p = deepcopy(self.base[0])
        t = p['process']['terminal']
        t.update(strict=False,strict_first=261,any_later_strict_loss=True,endpoint_strict_loss=True,
                 followed=False,strict20=None)
        self.assertEqual(card.describe([p])['late'],1)
        self.assertIsNone(card.describe([p])['strict20'])
        t['strict20']=False
        with self.assertRaises(ValueError):
            card.describe([p])

    def test_different_kinds_of_gain(self):
        lost = next(p for p in self.base if p['process']['terminal']['endpoint_strict_loss'] is True)
        never = next(p for p in self.base if p['process']['terminal']['strict_first'] is None)
        won = next(p for p in self.base if p['process']['terminal']['strict'])
        t = lost['process']['terminal']['strict_first']
        group = [(lost,won,t),(lost,won,t-1),(never,won,15),(won,never,6),(never,never,None),(won,won,None)]
        a = card.compare([({'trigger':tick},p,q) for p,q,tick in group])
        b = independent.contrast([({'physical':p},{'physical':q},tick) for p,q,tick in group])
        self.assertEqual(a,b)
        self.assertEqual(a['pairs']['strict'],dict(gained=3,lost=1,kept=1,neither=1))
        for field in ('saved_from_reached_prefix','original_loss_but_not_reached_at_return','new_from_never',
                      'lost_if_returned_before_first'):
            self.assertEqual(a[field],1)

    def test_partial(self):
        from unittest.mock import patch
        with patch.object(audit,'evidence',return_value=(self.plan,self.base,self.actions,self.rows[:4])):
            with self.assertRaises(ValueError):
                card.calculate()


if __name__=='__main__':
    unittest.main()
