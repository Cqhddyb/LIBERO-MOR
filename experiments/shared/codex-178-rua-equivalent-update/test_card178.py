from copy import deepcopy
from dataclasses import replace
import unittest

import card178 as card
from card178 import metric as m


class Observer(unittest.TestCase):
    def setUp(self):
        self.c = m.Endpoint('x','ctx','plate','tray',True,False,False,'0','DONE')
        self.a = [m.Answer('x','ctx',dest,switch,str(i),word) for i,(dest,switch,word) in enumerate([
            ('plate',False,'DONE'),('plate',True,'FAILED'),('tray',False,'FAILED'),('tray',True,'INVALID')])]

    def test_equivalence_is_not_correctness(self):
        p = m.compare([self.c],reversed(self.a))
        self.assertEqual(p['actual']['by_truth']['positive']['responses'],{'DONE->FAILED':1})
        self.assertIsNone(p['actual']['by_truth']['negative']['both_correct']['rate'])
        self.assertEqual(p['alternative']['switch']['invalid_negative'],1)
        self.assertEqual(p['alternative']['switch']['failed_if_negative']['n'],0)
        self.assertEqual(p['actual_to_alternative']['keep']['flipped']['both_correct']['n'],1)
        b = p['actual_to_alternative']['switch']['flipped']
        self.assertEqual(b['invalid_pairs'],1)
        self.assertIsNone(b['changed_if_legal']['rate'])
        self.assertEqual(p['all_four_correct']['rate'],0)
        for r in p['constants'].values():
            self.assertEqual(r['actual_to_alternative']['flipped']['both_correct']['rate'],0)

    def test_both_negative_or_other_positive(self):
        for other in (False,True):
            c = replace(self.c,actual_truth=False,alternative_truth=other,original_switch=True,
                        original_key='1',original_declaration='FAILED')
            rows = [replace(a,declaration='DONE' if other and a.destination=='tray' else 'FAILED') for a in self.a]
            g = m.compare([c],rows)
            self.assertEqual(g['all_four_correct']['rate'],1)
            self.assertEqual(g['actual_to_alternative']['keep']['flipped']['pairs'],int(other))
            self.assertEqual(g['actual_to_alternative']['switch']['unchanged']['pairs'],int(not other))

    def test_missing_duplicate_and_drift(self):
        for bad in [self.a[:-1],self.a+[self.a[0]]]+[[replace(self.a[0],**kw)]+self.a[1:] for kw in [
                {'declaration':'FAILED'},{'request':'y'},{'context':'stale'},{'destination':'box'},
                {'key':'changed'},{'switched':True}]]:
            with self.assertRaises(ValueError):
                m.compare([self.c],bad)
        with self.assertRaises(ValueError):
            m.compare([self.c,self.c],self.a)
        with self.assertRaises(ValueError):
            replace(self.c,actual_truth=1)
        with self.assertRaises(ValueError):
            replace(self.a[1],declaration='ERROR')

    def test_one_visible_packet_one_answer(self):
        extra = replace(self.c,request='y')
        more = [replace(a,request='y') for a in self.a]
        g = m.compare([self.c,extra],self.a+more)
        self.assertEqual((g['requests'],g['positions'],g['unique_inputs'],g['other_unique_inputs']),(2,8,4,3))
        for kw in ({'key':'other'},{'declaration':'DONE'}):
            with self.assertRaises(ValueError):
                m.compare([self.c,extra],self.a+more[:3]+[replace(more[-1],**kw)])
        with self.assertRaises(ValueError):
            m.compare([self.c],self.a[:3]+[replace(self.a[-1],key='0')])

    def test_pilot_reconstruction_and_invalid_session(self):
        plan,lookup,_ = card.locked()
        pilot = card.skill.read(card.HERE/'pilot.json')
        self.assertEqual(card.runner.check(plan,lookup,'pilot',pilot),card.PILOT)
        known = {k:card.evidence()['records'][i]['queries'][3] for k,i in plan['known'].items()}
        calls = known | {x['key']:x['call'] for x in pilot['rows']}
        rows = [card.question_set(i,plan,lookup,calls) for i in range(4)]
        report = m.evaluate(card.tables(rows))
        self.assertEqual(report['unique_inputs'],16)
        self.assertEqual(report['original']['done_if_positive']['d'],4)
        for k,v in [('wait_ns',1),('key','0'*64)]:
            bad = deepcopy(pilot)
            bad['rows'][0][k] = v
            with self.assertRaises(ValueError):
                card.runner.check(plan,lookup,'pilot',bad)
        with self.assertRaises(ValueError):
            card.runner.check(plan,lookup,'rest',pilot)
