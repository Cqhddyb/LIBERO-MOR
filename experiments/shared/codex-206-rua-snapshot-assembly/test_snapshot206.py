from dataclasses import replace
from itertools import permutations
import unittest

import card206 as c
from card206 import Snapshot,Stamp


def packet(sensor,t,value):
    return Stamp.capture('e','masked',sensor,t,value),value


class CoTimed(unittest.TestCase):
    def setUp(self):
        self.rule = Snapshot('e','masked',8,('front','wrist'),(0,1))
        self.front = packet('front',8,b'fresh')
        self.old = packet('front',7,b'old')
        self.hand = packet('wrist',8,b'hand')

    def test_order_independent_and_cacheable(self):
        for order in permutations((self.front,self.old,self.hand,self.front)):
            (receipt,values), = self.rule.assemble(order)
            self.assertEqual(receipt.stamps,(self.front[0],self.hand[0]))
            self.assertEqual(values,(b'fresh',b'hand'))
            self.assertEqual(self.rule.select(s for s,_ in order),(receipt,))

    def test_no_substitution_on_missing(self):
        for rows,expected in [([],('front','wrist')),([self.hand,self.old],('front',)),([self.front],('wrist',))]:
            (receipt,payload), = self.rule.assemble(rows)
            self.assertEqual(receipt.missing,expected)
            self.assertIsNone(receipt.stamps)
            self.assertIsNone(payload)
        controlled = replace(self.rule,schedules=((0,0),(1,0)))
        a,b = controlled.assemble([self.old,self.hand])
        self.assertIsNone(a[1])
        self.assertEqual(b[1],(b'old',b'hand'))

    def test_wrong_identity_or_time_even_for_unused_event(self):
        s,value = self.old
        for field in (dict(episode='other'),dict(profile='raw'),dict(sensor='depth'),dict(tick=9),dict(tick=6),
                      dict(tick=True),dict(digest='broken')):
            self.assertRaises(ValueError,self.rule.assemble,[self.front,self.hand,(replace(s,**field),value)])
        self.assertRaises(ValueError,Snapshot('e','masked',8,('front','wrist')).assemble,[self.old])

    def test_conflicts_tampering_and_mutable_aliases(self):
        for bad in [packet('front',8,b'different'),(self.old[0],b'changed'),(self.hand[0],b'bad'),
                    (self.front[0],bytearray(b'fresh'))]:
            self.assertRaises(ValueError,self.rule.assemble,[self.old,self.front,self.hand,bad])

    def test_no_cross_request_cache_or_order_inference(self):
        same = packet('front',7,b'fresh')
        receipt,_ = self.rule.assemble([self.front,self.hand])[0]
        self.assertEqual(receipt.stamps[0].tick,8)
        receipt,data = self.rule.assemble([same,self.hand])[0]
        self.assertIsNone(data)
        self.assertEqual(receipt.missing,('front',))

    def test_immutable_explicit_contract(self):
        for fields in (dict(tick=True),dict(channels=('a','a')),dict(channels=['front']),dict(allowed_ages=(1,)),
                       dict(schedules=((0,False),)),dict(schedules=((0,0),(0,0))),dict(schedules=((2,0),)),
                       dict(schedules=((0,),)),dict(allowed_ages=(0,-1)),dict(allowed_ages=(0,9))):
            self.assertRaises(ValueError,replace,self.rule,**fields)

    def test_source_pin(self):
        r = c.locked()
        self.assertEqual(c.pin(r),'ba1bf869d8aed2292dfcbc155606dc87512abf01e498965fe5c40318fd03aad8')
        self.assertEqual([x['group'] for x in r['histories']],[i//2 for i in range(40)])
