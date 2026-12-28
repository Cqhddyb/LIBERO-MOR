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

    def test_masked_hybrid_cache_fans_out_but_cannot_replace_a_lost_frame(self):
        import numpy as np
        from vla_diag_rua_hybrid import Frames
        def capture(camera):
            return np.full((256,256,3),99,dtype=np.uint8)
        def mask(t,name,profile,raw):
            return np.zeros_like(raw) if name=='front' else raw
        frames = Frames(capture,mask,version='test',permissions={'masked':('front','wrist')})
        frames.bind()
        def snap(t,s):
            return packet(s,t,frames.read(t,s,'masked').tobytes())
        old = snap(7,'front')
        fresh = snap(8,'front')
        again = snap(8,'front')
        wrist = snap(8,'wrist')
        self.assertEqual((frames.requests,frames.captures,frames.hits),(4,3,1))
        (meta,values), = self.rule.assemble([wrist,fresh,again,old])
        self.assertEqual(values,(bytes(256*256*3),wrist[1]))
        self.assertEqual(tuple(s.tick for s in meta.stamps),(8,8))
        self.assertEqual(old[1],fresh[1])
        self.assertIsNone(self.rule.assemble([wrist,old])[0][1])

    def test_frozen_counts_against_order_multiplicities(self):
        doc = c.check()
        self.assertEqual(c.pin(doc),'b71e13e54d942349e4f65ceeec9c6e1c11d12732d6db6f65178e4f1013c961af')
        self.assertEqual((doc['new_policy_calls'],doc['new_robot_episodes']),(0,0))
        n = doc['counts']
        # Each channel's two times can finish in either order, with equal multiplicity.
        self.assertEqual(n['full_orders'],40*720)
        self.assertEqual(n['full_last_stale'],40*7*90)
        self.assertEqual(n['full_last_split_cameras'],40*4*90)
        self.assertEqual(n['scheduled_matches'],40*720*4)
        self.assertEqual(n['drop_orders'],40*3*4*30)
        self.assertEqual(n['drop_last_stale'],n['drop_orders'])
        for name in c.CHANNELS:
            self.assertEqual(n['withheld_'+name],40*120)

    def test_source_pin(self):
        r = c.locked()
        self.assertEqual(c.pin(r),'ba1bf869d8aed2292dfcbc155606dc87512abf01e498965fe5c40318fd03aad8')
        self.assertEqual([x['group'] for x in r['histories']],[i//2 for i in range(40)])
