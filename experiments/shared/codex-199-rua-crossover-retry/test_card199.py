from copy import deepcopy
from fractions import Fraction
import unittest

import card199 as card
from card199 import api, p


class PhysicalAudit(unittest.TestCase):
    def test_partial_never_grades(self):
        partial = {-1:p.read(p.HERE/'pilot.json')}
        doc,data = card.collect(partial)
        self.assertIsNone(data)
        self.assertIsNone(doc['paired'])
        self.assertEqual(len(doc['pending']),44)
        full = card.registration()
        self.assertRaises(ValueError,api.results,full,card.EXTERNAL,[])
        partial[-1][0]['wire']['queries'][0]['input'] = 'd'*64
        self.assertRaises(ValueError,p.check,0,partial[-1][0])

    def test_bound_raw_records(self):
        plan = card.registration()
        self.assertEqual(api.register(plan)[0],card.EXTERNAL)
        plan['anchors'] = plan['anchors'][:2]
        pin = api.register(plan)[0]
        pilot = p.read(p.HERE/'pilot.json')
        rows = [r for i,d in enumerate(pilot) for r in card.pack(i,d)[0]]
        out = api.results(plan,pin,rows)
        a,b = [out[k['parent']] for k in plan['anchors']]
        self.assertEqual([api.resolve(r,'same') for r in (a,b)],['a','b'])
        self.assertEqual([api.resolve(r,'switch') for r in (a,b)],['b','a'])
        self.assertEqual(api.score(out)['strict']['policies']['switch']['skill_calls'],52)
        self.assertRaises(ValueError,api.results,plan,pin,rows[:-1]+[rows[0]])
        for field,value in [('first_input','3'*64),('calls',28),('calls',24.),('hz',10),('arm','b'),
                            ('motion',rows[0]['motion']),('skill',rows[1]['skill']),('contact',0)]:
            bad = deepcopy(rows)
            bad[2][field] = value
            self.assertRaises(ValueError,api.results,plan,pin,bad)
        plan['anchors'][0]['source'] = 'b'
        self.assertRaises(ValueError,api.results,plan,pin,rows)

    def test_equal_counts_and_ties(self):
        out = {}
        for i in range(8):
            d = dict(source='a' if i%2 else 'b')
            for k,bit in zip(api.RELATIVE,f'{i:03b}',strict=True):
                arm = api.resolve(d,k)
                d[arm] = dict(strict=bit=='1',supported=False,calls=dict(hold=0,a=24,b=28)[arm])
            out[i] = d
        choices = {i:('hold' if i>=4 else 'same' if i>=2 else 'switch') for i in out}
        x = api.score(out,choices)
        self.assertEqual((x['strict']['oracle'],x['strict']['disagreements'],x['supported']['oracle']),(7,6,0))
        self.assertEqual(set(x['strict']['hold_same_switch'].values()),{1})
        r = x['strict']['policies']['selected']
        self.assertEqual((r['successes'],r['on_disagreements'],r['gains'],r['losses'],r['skill_calls']),(7,6,3,0,104))
        self.assertEqual(Fraction(**r['same_allocation_uniform']),4)
        for c in ({},dict.fromkeys(out,'a'),dict.fromkeys(out,'invalid')):
            self.assertRaises(ValueError,api.score,out,c)

    def test_no_contact_and_direct_support(self):
        plan = card.registration()
        plan['anchors'] = plan['anchors'][:1]
        pin = api.register(plan)[0]
        rows,_ = card.pack(0,p.read(p.HERE/'pilot.json')[0])
        for r in rows:
            r.update(window='3'*10,contact=False)
        rows[1]['contact'] = True
        rows[2]['window'] = '1'+'3'*9
        item = api.results(plan,pin,rows)[rows[0]['parent']]
        self.assertTrue(item['hold']['supported'])
        self.assertFalse(item['b']['strict'])
        self.assertTrue(item['a']['strict'])
        self.assertFalse(item['a']['supported'])


class CompleteCrossover(unittest.TestCase):
    def test_same_allocation_different_returns(self):
        doc = card.check()
        self.assertEqual(card.sha(card.encode(doc)),'78278b95b41f31f9c3a84060032fbaa5c51774cdd2974904e3bddc1c62cf0c06')
        self.assertIsNone(doc['full_48_score'])
        self.assertEqual((doc['pending'],doc['excluded_returns'],len(doc['ledger'])),([],[42,43],46))
        results = doc['paired']['scores']
        self.assertEqual(results['all']['strict'],results['all']['supported'])
        main = results['all']['strict']
        self.assertEqual((main['disagreements'],main['oracle']),(11,28))
        self.assertEqual([main['hold_same_switch'][f'{i:03b}'] for i in range(8)],[18,4,0,2,0,4,1,17])
        for name,w,g,l in [('same',20,2,4),('switch',27,6,1)]:
            r = main['policies'][name]
            self.assertEqual((r['successes'],r['gains'],r['losses'],r['skill_calls']),(w,g,l,1196))
            self.assertEqual(r['allocation'],dict(a=23,b=23,hold=0))
        self.assertEqual(results['matched_origin']['strict']['policies']['switch']['successes'],21)
        self.assertEqual(doc['paired']['recorded_clocks']['hold']['n'],44)
