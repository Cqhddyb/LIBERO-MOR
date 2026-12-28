import copy
import unittest

import card190 as c
from card190 import card, p


class PilotRecount(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pilot = p.read(p.HERE/'pilot.json')
        cls.res,cls.items = c.collect(p.locked(),c.PLAN,c.PILOT,{-1:cls.pilot})

    def test_missing_receipts_not_zero(self):
        self.assertEqual(len(self.res['missing']),234)
        self.assertIsNone(self.res['scores'])
        self.assertRaises(ValueError,c.collect,p.locked(),c.PLAN,c.PILOT,{-1:self.pilot,0:self.pilot})

    def test_placement(self):
        for atom,label in [('bp','requested'),('ap','other_object'),('br','other_receiver'),('ar','other_both')]:
            self.assertEqual(card.placement('bp',{k:k==atom for k in p.bank.ASSIGNMENTS[:4]}),label)
        self.assertEqual(card.placement('bp',dict(ap=True,ar=True,bp=False,br=False)),'multiple')
        self.assertRaises(ValueError,card.placement,'bp',dict(ap=False,bp=False,br=False))

    def test_pilot_events_and_empty_pairs(self):
        result = card.score(self.items,10,('akita_black_bowl','porcelain_mug'))
        x = result['single']['all']
        self.assertEqual(x['placement']['other_object'],1)
        self.assertEqual(x['events']['first_pass']['yes'],0)
        self.assertEqual(x['events']['strict']['yes'],1)
        self.assertEqual(x['events']['with_extra_close']['yes'],1)
        self.assertEqual(result['composition']['strict']['n'],2)
        self.assertEqual(result['single']['coffee_to_floor']['strict']['n'],0)
        self.assertEqual(result['dual']['coffee_to_floor']['incomplete'],2)
        self.assertEqual(result['single']['placement_without_pilot_objects']['n'],0)

    def test_stage_precedence(self):
        flags = dict(strict=False,ever_strict=True,touch=False,grasp=False)
        self.assertEqual(card.phase(flags),'strict_then_lost')
        self.assertEqual(card.phase(dict(flags,strict=True)),'strict')
        self.assertRaises(ValueError,card.four_way,[(False,None)])

    def test_not_just_a_hash(self):
        d = copy.deepcopy(self.pilot[0])
        d['result']['physical']['endpoint']['window'][0] = '3333333333'
        d['result']['replay'] = p.sha(p.encode(d['result']['physical']))
        self.assertRaises(ValueError,p.check,p.locked(),0,d)
        d = copy.deepcopy(self.pilot[4])
        d['result']['online']['query_ticks'].pop()
        self.assertRaises(ValueError,p.check,p.locked(),4,d)
