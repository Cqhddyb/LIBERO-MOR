from itertools import product
import unittest

import exam124 as e
from score124 import paired_margins


class Readout(unittest.TestCase):
    def test_ties_invalid_and_unscored_items(self):
        self.assertEqual(e.choice(.5,.5),'INVALID')
        self.assertEqual(e.choice(-1.,-2.),'A')
        self.assertEqual(e.choice(-1.,.2),'B')
        for val in (None,float('nan'),float('inf'),True):
            with self.assertRaises(ValueError):
                e.choice(val,.2)

    def test_bias_cancellation(self):
        def cells(scale):
            for land,want,first in product(('plate','basket'),('plate','basket'),('open','keep')):
                yield 'x',land,want,first,100+scale*(1 if (land==want)==(first=='open') else -1)
        for sign,k in [(1,'correct'),(-1,'reversed'),(0,'tied')]:
            self.assertEqual(paired_margins(cells(sign))[k],2)
        rows = list(cells(1))
        for incorrect in (rows[:-1],rows[2:],rows+[rows[0]],[]):
            with self.assertRaises(ValueError):
                paired_margins(incorrect)

    def test_different_contract_on_identical_inputs(self):
        spec,_ = e.panel('2b')
        self.assertNotEqual(e.identity('2b'),e.e.identity('2b'))
        j = spec['jobs'][0]
        row = dict(query=j['query'],prompt=j['prompt'],request=j['request'],input_tokens=j['input_tokens'],
                   a=1.,b=2.,top_in_ab=False,ms=12.)
        self.assertEqual(e.check_reply(j,row),'B')
        for key,val in [('query','wrong'),('a',float('nan')),('input_tokens',0),('top_in_ab',None),('button','B')]:
            with self.assertRaises(ValueError):
                e.check_reply(j,dict(row,**{key:val}))

    def test_paired_receipts_no_native_score_replacement(self):
        import card124
        report = card124.check()
        self.assertEqual((report['new_episodes'],report['new_generations'],report['new_forwards']),(0,0,96))
        small,large = [report['scores'][size] for size in ('2b','8b')]
        self.assertIsNone(small['visual_native_valid_agreement']['rate'])
        self.assertEqual(small['restricted']['visual']['buttons']['A'],24)
        self.assertEqual(large['restricted']['visual']['actions']['keep'],24)
        for model in (small,large):
            self.assertEqual(model['visual_score_order'],dict(correct=3,reversed=3,tied=0,n=6))
            self.assertEqual(model['restricted']['visual']['same_text_switch_image']['both_correct'],0)
