"""Synthetic pairing and per-call cost checks. No inference or exam outcomes."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from seal253 import paired as api, digest


class Pairing(unittest.TestCase):
    def setUp(self):
        x,y,z = [digest(n) for n in range(3)]
        self.manifest = dict(positions=[dict(matched=[x,y],misbound=[y,x],withheld=[z,z]),
                                        dict(matched=[z,y],misbound=[x,z],withheld=[x,y])],
                             pilot=[x],rest=[y,z])
        self.worker = digest('test_worker')
        calls = [dict(question=q,logits=score,local_ns=10,wait_ns=12)
                 for q,score in zip([x,y,z],[[8.,1.],[4.,3.],[2.,2.]],strict=True)]
        self.evidence = dict(schema=api.single.SCHEMA,schedule=digest(self.manifest),worker=self.worker,calls=calls)

    def calculate(self):
        return api.freeze(self.manifest,digest(self.manifest),self.worker,self.evidence)

    def test_letter_only(self):
        for delta in (-3,0,2.25):
            out = api.split([delta,0],[delta,0])
            self.assertEqual(out,dict(skill=0,symbol=delta,choice=None))
        # Same letter for both questions can mask different margins.
        self.assertEqual(api.split([8.,1.],[4.,3.]),dict(skill=3.,symbol=4.,choice=0))

    def test_exchanging_controllers(self):
        a = api.split([8.,1.],[4.,3.])
        b = api.split([4.,3.],[8.,1.])
        self.assertEqual((a['skill'],a['symbol'],a['choice']),(-b['skill'],b['symbol'],1-b['choice']))
        # Offset applied to A in both bindings changes symbol, not skill.
        c = api.split([1.,1.],[-3.,3.])
        self.assertEqual((a['skill'],a['choice']),(c['skill'],c['choice']))
        self.assertNotEqual(a['symbol'],c['symbol'])

    def test_both_costs_not_one(self):
        a = self.calculate()
        self.assertEqual(a['total'],dict(unique=3,logical=12,local_ns=30,wait_ns=36))
        self.assertEqual(a['costs']['matched']['both'],dict(unique=3,logical=4,local_ns=30,wait_ns=36))
        self.assertEqual(a['costs']['matched']['A_is_right']['unique'],1)
        self.assertEqual(a['rows'][0]['withheld']['choice'],None)
        self.assertTrue(a['rows'][0]['withheld']['identical'])
        self.assertEqual(a['rows'][0]['misbound']['choice'],1)
        self.evidence['calls'].reverse()
        other = self.calculate()
        for field in ('total','rows','costs'):
            self.assertEqual(a[field],other[field])

    def test_bad_numbers(self):
        for a in ([True,0],[float('inf'),1],[1],[2.,float('nan')],[1e308,-1e308]):
            with self.assertRaises(ValueError):
                api.split(a,[0.,1.])

    def test_missing_or_duplicate(self):
        old = deepcopy(self.evidence)
        self.evidence['calls'].pop()
        with self.assertRaises(ValueError):
            self.calculate()
        self.evidence = old
        self.evidence['calls'].append(old['calls'][0])
        with self.assertRaises(ValueError):
            self.calculate()

    def test_same_choice_with_different_raw_ties(self):
        self.assertEqual(api.split([0,0],[1,0])['choice'],1)
        self.assertEqual(api.split([0,1],[0,0])['choice'],1)
        self.assertIsNone(api.split([1,0],[2,1])['choice'])


if __name__=='__main__':
    unittest.main()
