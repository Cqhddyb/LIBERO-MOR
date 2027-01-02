"""Synthetic receipts; no simulator, image, command tape or fitted actor required."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import read478 as reader
from test478 import fake_fit, fixture
from fit478 import carry, check, digest
from parity478 import release, audit, summary


class Recount(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat = carry.catalog()
        cls.fit = fake_fit(check(cls.cat))
        cls.reg = release(cls.cat,cls.fit,'pilot')
        cls.ev = fixture(cls.cat,cls.reg,cls.fit)
        cls.checked = audit(cls.cat,cls.fit,cls.reg,cls.ev,{k:digest(v) for k,v in cls.ev.items()})

    def test_independent_delivery(self):
        pair = reader.phase_report(self.cat,self.fit,'pilot',None,self.reg,self.ev,self.checked[0])
        self.assertEqual(pair,self.checked)
        s = summary([pair])
        reader.accounting(s)
        self.assertIn('8 paired requests',reader.text_card({'summary':s}))

    def test_empty_loaded_opportunities(self):
        s = summary([self.checked])
        arm = s['outcomes']['hybrid']
        arm.update(loaded_takeovers=0,not_loaded_next=0)
        self.assertIn('n/a (no loaded switches)',reader.text_card({'summary':s}))
        arm.update(loaded_takeovers=2,not_loaded_next=1)
        self.assertIn('on next tick: 1/2',reader.text_card({'summary':s}))

    def test_refuse_seal_and_wrong_parent(self):
        proof = deepcopy(self.checked[0])
        proof['seals']['direct'] = proof['seals']['hybrid']
        with self.assertRaises(ValueError):
            reader.phase_report(self.cat,self.fit,'pilot',None,self.reg,self.ev,proof)
        with self.assertRaises(ValueError):
            reader.phase_report(self.cat,self.fit,'rest',digest(proof),self.reg,self.ev,self.checked[0])
        with self.assertRaises(ValueError):
            reader.phase_report(self.cat,self.fit,'pilot',None,self.reg,{'direct':self.ev['direct']},proof)

    def test_refuse_denominator_shift(self):
        for k in ('delegated','reads','captures','hits','actionable','switch_to_direct','sim_ns','wait_ns',
                  'other_ns','wall_minus_sim_ns'):
            s = summary([self.checked])
            s['transport']['hybrid'][k] += 1
            with self.assertRaises(ValueError,msg=k):
                reader.accounting(s)
        s = summary([self.checked])
        s['outcomes']['hybrid']['episodes']['strict'] -= 1
        with self.assertRaises(ValueError):
            reader.accounting(s)


if __name__=='__main__':
    unittest.main()
