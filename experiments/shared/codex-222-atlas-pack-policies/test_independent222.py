"""Published pilots and synthetic edge cases; never infer panel results from partial coverage."""
from copy import deepcopy
import unittest

import independent222 as audit


def raw():
    zero = '0'*560
    bodies = ['a_1','b_1','basket_1','plate_1','c_1']
    other = {k:dict(max_mm=0,max_deg=0,contact_ticks=0,within_limits=True) for k in bodies[-2:]}
    return dict(close_segments=[30,60],streams=dict(fingers=dict.fromkeys(bodies,zero),
        atoms=dict(ar=zero,ap=zero,br=zero,bp=zero),
        collateral=dict(contact_ticks=0,minimal_effect=True,by_body=other)))


def score(data):
    return audit.outcome('desk--basket--a--b',data)


class Offline(unittest.TestCase):
    def test_whole_window_and_one_tick_late(self):
        for first in (540,541,560):
            data = raw()
            digits = '0'*(first-10)+'3'*(570-first)
            data['streams']['atoms'].update(ar=digits,br=digits)
            event = score(data)
            self.assertEqual(event['first'],first)
            self.assertEqual(event['retention'],{'tie':1})
            self.assertTrue(event['flags']['strict'])
            self.assertEqual(event['flags']['followed'],first<=540)
            self.assertEqual(event['flags']['strict20'],first<=540)

    def test_local_contact_only_and_reverse_leader(self):
        data = raw()
        data['streams']['atoms'].update(br='3'*10+'1'+'3'*549,ar='0'*20+'3'*540)
        data['streams']['fingers']['a_1'] = '0'*10+'333'+'0'*547
        r = score(data)['retention']
        self.assertEqual([r[k] for k in ['br','retained','only_contact','gap_ticks','finger','predicate']],[1,1,1,1,0,0])
        data['streams']['atoms'].update(br='0'*550+'3'*10,ar='0'*560)
        self.assertEqual(score(data)['retention'],{'br':1,'no_followup':1})

    def test_strict_and_tolerant_differ_both_ways(self):
        data = raw()
        s = data['streams']
        s['atoms'].update(ar='3'*560,br='3'*560)
        s['fingers']['basket_1'] = '0'*559+'1'
        a = score(data)['flags']
        self.assertTrue(a['tolerant'] and not a['strict'] and a['strict20'] and a['strict_lost_by_end'])
        s['fingers']['basket_1'] = '0'*560
        s['collateral']['by_body']['c_1'].update(max_deg=11,within_limits=False)
        s['collateral']['minimal_effect'] = False
        b = score(data)['flags']
        self.assertTrue(b['strict'] and not b['tolerant'])
        self.assertEqual(audit.paired([(a['strict'],a['tolerant']),(b['strict'],b['tolerant'])]),
                         dict(n=2,both=0,left_only=1,right_only=1,neither=0))

    def test_two_grips_need_a_release(self):
        self.assertEqual(audit.grips('3330033300333'),1)
        self.assertEqual(audit.grips('333012333'),2)
        self.assertEqual(audit.grips('3300033'),0)

    def test_real_pilots_only(self):
        plan = audit.roster()
        for name in audit.CHUNKS:
            pilots = audit.read(audit.HERE/(name+'-pilot.json'))
            checked = [audit.receipt(plan,name,i,d) for i,d in zip((0,17),pilots,strict=True)]
            stats = audit.summarize(checked)
            self.assertEqual(stats['n'],2)
            self.assertEqual((stats['strict'],stats['tolerant']),(0,0))
            self.assertEqual(stats['first_placement']['retained'],int(name=='molmo'))
            self.assertEqual(audit.timer(checked,'full')['totals']['calls'],112 if name=='molmo' else 94)
            self.assertEqual(audit.timer(checked,'first_strict'),dict(n=0,totals=None))
            self.assertRaises(ValueError,audit.receipt,plan,name,17,pilots[0])
            tampered = deepcopy(pilots[0])
            tampered['online']['clock']['full']['blocked_s'] = 0
            self.assertRaises(ValueError,audit.receipt,plan,name,0,tampered)
            tampered = deepcopy(pilots[0])
            tampered['physical']['states'] = '0'*64
            self.assertRaises(ValueError,audit.receipt,plan,name,0,tampered)

    def test_pilot_equivalence_to_host(self):
        import card222 as host
        plan = audit.roster()
        for name in audit.CHUNKS:
            docs = audit.read(audit.HERE/(name+'-pilot.json'))
            _,old = host.collect(name,{-1:docs})
            actual = [audit.receipt(plan,name,i,d) for i,d in zip((0,17),docs,strict=True)]
            self.assertEqual(audit.summarize(actual),host.summary(list(old.values())))
