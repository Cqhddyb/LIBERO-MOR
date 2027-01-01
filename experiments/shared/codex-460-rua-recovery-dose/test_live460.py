"""Synthetic menu and registration tests, no real model requests or simulation."""
from itertools import product
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import live460 as a
from live460 import menu, live
import test413


class Menu(unittest.TestCase):
    def setUp(self):
        self.panel = []
        for i,(k,s,l,retry) in enumerate(product((False,True),repeat=4)):
            self.panel.append(dict(request=str(i),options={'keep':k,'long':l},audit_only={'short':s},
                                   selected='long' if retry else 'keep',actual=l if retry else k))
        self.ids = [r['request'] for r in self.panel]

    def test_exhaustive(self):
        result = menu.card(self.panel,self.ids,'keep')
        self.assertEqual(result['outcomes'],dict(achieved=8,choice_miss=4,outside_menu=2,unresolved=2))
        self.assertEqual(result['possible_in_menu'],12)
        self.assertEqual(result['possible_in_tested_set'],14)
        for item,n in [('rescue',4),('harm',4),('informative',8)]:
            self.assertEqual(result[item],dict(numerator=n//2,denominator=n,rate=.5))

    def test_no_opportunities_is_not_zero(self):
        result = menu.card(self.panel[:1],self.ids[:1],'keep')
        for key in ('rescue','harm','informative'):
            self.assertEqual(result[key],dict(numerator=0,denominator=0,rate=None))

    def test_scope_and_choice(self):
        for raw in (self.panel[:-1],self.panel[::-1],self.panel[1:]+self.panel[1:2]):
            self.assertRaises(ValueError,menu.card,raw,self.ids,'keep')
        for change in (dict(actual=True),dict(selected='short'),dict(actual=0),dict(audit_only={'long':True}),
                       dict(options={'keep':False,'long':None}),dict(audit_only={'novel':False})):
            self.assertRaises(ValueError,menu.card,[dict(self.panel[0],**change)]+self.panel[1:],self.ids,'keep')

    def test_independent_action_manifest(self):
        m = dict(expected=self.ids, default='keep', options=['keep','long'], audit_only=['short'])
        self.assertEqual(menu.score(m,self.panel), menu.card(self.panel,self.ids,'keep'))
        for invalid in (dict(options=['long','keep','other']), dict(audit_only=['short','short']),
                        dict(expected=self.ids[::-1]),dict(default='short'),dict(extra=1)):
            self.assertRaises(ValueError,menu.score,dict(m,**invalid),self.panel)
        for row in (None,{},dict(self.panel[0],secret=True),dict(self.panel[0],audit_only=None)):
            self.assertRaises(ValueError,menu.score,m,[row]+self.panel[1:])

    def test_duplicate_fields(self):
        self.assertRaises(ValueError,menu.parse,'[{"options":{"long":false,"long":true}}]')
        self.assertEqual(menu.parse('[true,false]'), [True,False])

    def test_bound_input(self):
        seen = a.history()
        _,q,k = test413.fixture(False)
        wire = a.ident(q,dict(key='b'*64),k['packet'])
        self.assertEqual(wire['decision'],k['decision'])
        self.assertEqual(wire['key'],a.digest([live.prev.q.VERSION,live.GATE,k['packet']]))
        a.lift.register(seen,wire)
        self.assertRaises(ValueError,a.lift.register,seen,wire)

    def test_old_inputs_distinct(self):
        stored = a.history()
        self.assertEqual({k:len(v) for k,v in stored.items()},dict(header=596,key=468,packet=576))
        self.assertTrue(a.own(a.read(a.LIVE/'plan.json')))
        for entry in a.read(a.LIVE/'plan.json')['batches']['pilot']['clean']['calls']:
            self.assertRaises(ValueError,a.lift.register,stored,entry)

    def test_two_conditions(self):
        rows = []
        for i,entry in enumerate(self.panel):
            def branch(hit):
                impact = {key:False for key in ('opposite','protected','ever_lost','lost_at_end')}
                v = dict(strict=hit,low_impact=hit,nominal20=hit,**impact)
                return dict(outcome=v,model_ns=11,generation_ns=10,
                            branch=dict(options={'keep':hit,'long':False},audit_only={'short':True},
                                        selected='keep',actual=hit))
            rows.append(dict(request=entry['request'],side=i%2,pair=str(i//2),clean=branch(True),half=branch(i%4!=2)))
        s = a.tally(rows)
        self.assertEqual((s['both_conditions'],s['complete_starts']),(12,4))
        self.assertEqual(s['half']['menu']['outcomes']['outside_menu'],4)
        self.assertRaises(ValueError,a.tally,rows[:-1])
        self.assertRaises(ValueError,a.tally,rows,self.ids[::-1])


if __name__=='__main__':
    unittest.main()
