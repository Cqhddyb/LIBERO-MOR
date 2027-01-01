"""Fabricated decisions and historical receipts only. No model, simulator or network."""
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import compare452 as a


class SameView(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan,cls.panel,cls.jobs,_,cls.ref = a.design()
        cls.keys = a.cross.validate(cls.panel)

    def test_order(self):
        self.assertEqual(self.plan,a.read(HERE/'plan.json'))
        self.assertEqual([x['header'] for x in self.plan['registration']],sorted(self.keys))
        self.assertEqual(len(self.keys),128)
        self.assertEqual(a.pin(a.small.enrollment()),self.plan['expected_gate'])

    def test_media(self):
        self.assertRaises(ValueError,a.small.qualify,a.read(a.src.HERE/'gate.json'))
        self.assertRaises(ValueError,a.small.qualify,a.read(a.v.MODEL/'gate.json'))
        bad = a.small.enrollment()
        bad['checks'][0]['generated'].append(0)
        self.assertRaises(ValueError,a.small.qualify,bad)

    def test_packet(self):
        job,old = self.jobs[0]
        fixture = a.read(a.v.MODEL/'gate.json')
        self.assertIs(a.checked(job,old,old,fixture),old['value'])
        for key in ('packet','input_tokens','header','output_tokens'):
            self.assertRaises(ValueError,a.checked,job,old,dict(old,**{key:'1'*64}),fixture)
        self.assertRaises(ValueError,a.checked,job,old,dict(old,wait_ns=True),fixture)

    def test_same_score_opposite_actions(self):
        flip = {h:not t['value'] for (j,t) in self.jobs for h in [j['header']]}
        card = a.cross.score(self.panel,flip)
        delta = a.comparison(card,self.ref)
        self.assertEqual(delta['correct']['HL'],dict(n=64,only_2b=32,only_8b=32,both=0,neither=0))
        self.assertEqual(delta['correct']['H']['only_2b'],32)
        self.assertEqual(delta['correct']['L']['only_8b'],32)
        self.assertEqual(delta['strict_lookup']['n'],64)
        self.assertEqual(delta['conflict_hold']['only_2b'],64)
        self.assertEqual(delta['robust_requests']['neither'],16)
        self.assertRaises(ValueError,a.comparison,dict(card,rows=card['rows'][::-1]),self.ref)

    def test_independent_changes(self):
        perfect = {key:(c[0]==c[2]) for r in self.panel['rows'] for c,key in r['keys'].items()}
        first = a.cross.score(self.panel,perfect)
        for r in self.panel['rows']:
            for c,key in r['keys'].items():
                if c[0]!=c[1]:
                    perfect[key] = not perfect[key]
        second = a.cross.score(self.panel,perfect)
        for k in ('coherent','branch_lookup'):
            self.assertEqual(first[k],second[k])
        self.assertNotEqual(first['conflicts'],second['conflicts'])
        self.assertEqual(a.comparison(first,second)['robust_starts']['both'],4)
        perfect.popitem()
        self.assertRaises(ValueError,a.cross.score,self.panel,perfect)

    def test_no_zip_truncation_or_integer_labels(self):
        for x,y in [([True],[]),([],[False]),([] ,[]),([0],[False]),([True],[1])]:
            self.assertRaises(ValueError,a.paired,x,y)


if __name__=='__main__':
    unittest.main()
