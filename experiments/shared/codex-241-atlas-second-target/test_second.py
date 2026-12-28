from copy import deepcopy
import json
import random
import unittest
from unittest.mock import patch

import card241 as c
from card241 import api, recount


def fixture(t=10, other=None, n=560):
    def target(stop):
        goal = '0'*n if stop is None else '0'*(stop-10)+'3'*(n-stop+10)
        return dict(goal=goal,fingers='0'*n)
    return dict(schema=api.VERSION,ticks=n,targets={'x':target(t),'y':target(other)})


def mark(d,key,t,mask):
    item = d['targets'][key]
    v = item['fingers']
    item['fingers'] = v[:t-1]+mask+v[t-1+len(mask):]
    return d


class Check(unittest.TestCase):
    def score(self,d):
        r = api.score(d)
        self.assertEqual(c.pin(r),c.pin(recount(d)))
        return dict(r,strict=False,tolerant=False)

    def test_one_tick_earlier_is_not_a_tie(self):
        self.assertEqual(self.score(fixture(None))['order'],'none')
        self.assertEqual(self.score(fixture(20,20))['order'],'tie')
        a = self.score(fixture(20,19))['follow']
        self.assertEqual((a['leader'],a['stage'],a['straddles_boundary']),('y','placed',True))
        self.assertFalse(self.score(fixture(20,30))['follow']['straddles_boundary'])

    def test_boundary_is_not_an_extra_contact(self):
        for mask,stage in [('3','no_touch'),('333','touch_only'),('3333','bilateral3_only')]:
            d = mark(fixture(),'y',10,mask)
            row = self.score(d)['follow']
            self.assertTrue(row['touched_by_boundary'])
            self.assertFalse(row['never_touched'])
            self.assertEqual(row['stage'],stage)
        row = self.score(mark(fixture(10,32),'y',12,'333'))['follow']
        self.assertEqual(row['stage'],'placed')
        self.assertTrue(row['bilateral3_after'])

    def test_remaining_opportunities(self):
        panel = {n:self.score(fixture(560-n)) for n in [0,1,9,10,279,280]}
        data = c.summary(panel)
        groups = data['by_remaining']
        self.assertEqual([groups[k]['n'] for k in ('zero','short','partial','full')],[1,2,2,1])
        self.assertIsNone(groups['zero']['stages'])
        self.assertIsNone(groups['zero']['touched_after'])
        self.assertEqual(data['at_least_ten']['n'],3)
        self.assertEqual(data['at_least_ten']['stages']['no_touch'],3)
        self.assertEqual(self.score(fixture(559,560))['follow']['stage'],'placed')

    def test_order_is_not_a_slot(self):
        d = mark(fixture(100,50),'x',61,'112')
        d['targets'] = dict(reversed(d['targets'].items()))
        x = self.score(d)
        self.assertEqual(x['follow']['leader'],'y')
        self.assertTrue(x['follow']['touched_after'])
        self.assertFalse(x['follow']['leader_recontact'])
        y = self.score(mark(d,'y',556,'1'))
        self.assertFalse(y['end']['y'])
        self.assertTrue(y['follow']['leader_recontact'])

    def test_common_not_individual_opportunities(self):
        a = self.score(fixture(280,550))
        b = self.score(fixture(551,279))
        c0 = self.score(fixture(281,551))
        z = c.paired({0:a,1:a},{0:b,1:c0})
        self.assertEqual((z['different_leader'],z['same_leader'],z['on_same_leader']),(1,0,None))
        x = self.score(mark(fixture(100),'y',101,'12'))
        z = c.paired({0:a},{0:x})['on_same_leader']
        self.assertEqual(z['touched_after']['right_only'],1)
        self.assertEqual(z['second_confirmed']['left_only'],1)
        self.assertRaises(ValueError,c.paired,{0:a},{1:a})

    def test_malformed_stream_is_not_absence(self):
        for bad in ['0'*559,'0'*561,'0'*559+'4',None,0]:
            d = fixture()
            d['targets']['x']['goal'] = bad
            self.assertRaises(ValueError,api.score,d)
        d = fixture()
        d['targets']['z'] = deepcopy(d['targets']['y'])
        self.assertRaises(ValueError,api.score,d)
        self.assertRaises(ValueError,json.loads,'{"a":1,"a":2}',object_pairs_hook=api.unique)

    def test_generated_edges(self):
        rng = random.Random(241)
        for _ in range(600):
            d = fixture(n=40)
            for target in d['targets'].values():
                target['goal'] = ''.join(rng.choices('0123',weights=[1,1,1,45],k=40))
                target['fingers'] = ''.join(rng.choices('0123',weights=[40,1,1,2],k=40))
            self.score(d)

    def test_both_policy_cards_required(self):
        with patch.object(c,'PAIRED',None):
            self.assertRaises(ValueError,c.build,'full')

    def test_example(self):
        self.assertEqual(self.score(api.example())['follow']['stage'],'bilateral3_only')
