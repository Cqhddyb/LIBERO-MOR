"""The interrupted grant cannot be replaced, paired partially or counted twice."""
from copy import deepcopy
import unittest

import card201 as card
import clocks201 as clocks
from card201 import p, stop


class StoppedTransfer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parts = {s:d for s,d in card.load().items() if s<=7}
        cls.proof = cls.parts[7]
        cls.six = {6:clocks.receipts()[6]}
        cls.doc = card.collect(cls.parts,readbacks=cls.six)

    def test_complete_pairs_only(self):
        doc = self.doc
        self.assertEqual(doc['withheld'],[4,5,22,23,68,69,98,99,118,119])
        self.assertEqual(doc['quarantine'],[4,22,68])
        self.assertEqual(doc['pending'],p.slots(8))
        self.assertEqual(doc['verified_returns'],114)
        self.assertIsNone(doc['full_score'])
        self.assertIsNone(doc['sensitivity'])
        self.assertEqual(doc['bindings']['interrupted7'],stop.PREFIX)
        self.assertNotIn('7',doc['bindings'])
        self.assertEqual(doc['routes']['interrupted7'],stop.PIN)
        self.assertEqual(set(doc['routes']['readbacks']),{'6'})
        for i,state in stop.EXCLUDED.items():
            d = doc['ledger'][str(i)]
            self.assertEqual(d['status'],state)
            self.assertNotIn('after',d)
            self.assertEqual(d['receipt'] is not None,i==98)
        self.assertRaises(ValueError,card.boundary,98,self.proof['prefix'][-1])

    def test_no_substitute_and_no_inferred_gate(self):
        self.assertRaises(ValueError,stop.verify,self.proof['prefix'])
        for k,v in [('exit_code',0),('source','0'*64),('destination','0'*64),('reserved_only',[]),
                    ('complete',stop.PREFIX),('missing_receipt',None),('excluded',[99]),
                    ('prefix',self.proof['prefix'][:8]),('evidence',self.proof['evidence'][:-1])]:
            self.assertRaises(ValueError,stop.verify,dict(self.proof,**{k:v}))
        bad = deepcopy(self.proof)
        bad['prefix'][8]['exclusive_at_end'] = False
        self.assertRaises(ValueError,card.unpack,{**self.parts,7:bad})

    def test_require_prior_complete_and_no_completion_for_seven(self):
        for grants in ({},{**self.six,7:self.six[6]}):
            self.assertRaises(ValueError,clocks.check_routes,self.parts,self.doc['bindings'],grants)
        bindings = dict(self.doc['bindings'],interrupted7='0'*64)
        self.assertRaises(ValueError,clocks.check_routes,self.parts,bindings,self.six)
        self.assertRaises(ValueError,clocks.check_routes,{s:v for s,v in self.parts.items() if s!=6},
                          self.doc['bindings'],{})

    def test_only_eight_paired_timers_added(self):
        docs,_ = card.unpack(self.parts)
        admit = {i:self.doc['ledger'][str(i)] for i in p.slots(7)[:8]}
        proof = self.doc['routes']
        result = clocks.split(docs,admit,proof)
        self.assertEqual(set(result),{'screened_secondary'})
        self.assertEqual(result['screened_secondary']['ticks'],4480)
        self.assertRaises(ValueError,clocks.split,docs,admit|{98:dict(status='new_hold')},proof)
        self.assertRaises(ValueError,clocks.split,docs,admit,dict(readbacks=proof['readbacks']))
        self.assertRaises(ValueError,clocks.split,docs,admit,dict(readbacks={'7':'not a receipt'}))
