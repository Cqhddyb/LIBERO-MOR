from copy import deepcopy
from itertools import product
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import card263 as card
from card263 import checker as gate, controls


class JudgeTests(unittest.TestCase):
    def setUp(self):
        self.base = next(controls())[1]
        self.doc,self.batch = card.audit('fixtures',controls())
        self.pin = self.doc['challenge']
        self.response = gate.reference(self.batch,self.pin)

    def test_dev(self):
        self.assertEqual(gate.pin({k:d for k,(d,_) in card.dev().items()}),card.DEV)

    def test_known_errors_are_detected(self):
        self.assertEqual(self.doc['n'],39)
        self.assertEqual(len(self.doc['controls']),9)
        self.assertTrue(all(c['wrong'] for c in self.doc['controls'].values()))

    def test_invariance(self):
        for _,case,truth in controls():
            for old,route,report in product(gate.ATOMS,(*gate.ATOMS,None),('DONE','FAILED',None)):
                obs = gate.judge(dict(case,initial=old,selected=route,report=report))
                self.assertEqual(tuple(obs[k] for k in gate.FIELDS),truth)

    def test_held_goal_and_direct_support_are_distinct(self):
        e = self.base['end']
        e['windows']['ap'] = '1'*10
        self.assertEqual(gate.judge(self.base),dict(strict=True,tolerant=True,supported=False))
        e['windows']['ap'] = '3'*10
        e['finger_ticks']['a'] = 1
        self.assertEqual(gate.judge(self.base),dict(strict=False,tolerant=False,supported=True))

    def test_boundary_and_other_union(self):
        row = self.base['end']['others']['b']
        for field in ('max_mm','max_deg'):
            for v,expected in [(10,True),(10+0.5e-9,True),(10+2e-9,False)]:
                row[field] = v
                self.assertIs(gate.judge(self.base)['tolerant'],expected)
            row[field] = 0
        for n in (True,-1,3):
            row['contact_ticks'] = n
            with self.assertRaises(ValueError):
                gate.judge(self.base)
        row['contact_ticks'] = 0
        self.base['end']['other_union'] = 1
        with self.assertRaises(ValueError):
            gate.judge(self.base)

    def test_invalid_physics(self):
        for key,v in [('other_union',True),('finger_ticks',{}),('windows',{'ap':'3'*10}),('others',None)]:
            with self.assertRaises(ValueError):
                gate.judge(dict(self.base,end=dict(self.base['end'],**{key:v})))
        for bad in [float('nan'),float('inf'),False,-1]:
            self.base['end']['others']['r']['max_mm'] = bad
            with self.assertRaises(ValueError):
                gate.judge(self.base)

    def test_reject_embedded_verdict_or_incomplete_window(self):
        for bad in (dict(strict=True),dict(ticks=270),dict(horizon=True),dict(ticks=281),dict(end=None)):
            with self.assertRaises(ValueError):
                gate.judge(dict(self.base,**bad))
        self.assertEqual(gate.judge(dict(self.base,ticks=279,end=None)),dict.fromkeys(gate.FIELDS))

    def test_missing_duplicate_or_swapped_answers(self):
        r = self.response['results']
        for v in [r[:-1],r[:1]+r[:-1],list(reversed(r))]:
            with self.assertRaises(ValueError):
                gate.compare(self.batch,self.pin,dict(self.response,results=v))

    def test_pin_and_binding(self):
        batch = deepcopy(self.batch)
        batch['cases'][0]['case']['report'] = 'DONE'
        for d in (self.pin,gate.pin(batch)):
            with self.assertRaises(ValueError):
                gate.compare(batch,d,self.response)
        duplicate = dict(self.batch,cases=self.batch['cases']*2)
        with self.assertRaises(ValueError):
            gate.reference(duplicate,gate.pin(duplicate))

    def test_wrong_and_missing_are_not_zero(self):
        self.response['results'][-1]['strict'] = False
        d = gate.compare(self.batch,self.pin,self.response)
        self.assertFalse(d['ok'])
        self.assertEqual(d['mismatch'],dict(strict=1,tolerant=0,supported=0))
        self.response['results'][0]['tolerant'] = 1
        with self.assertRaises(ValueError):
            gate.compare(self.batch,self.pin,self.response)

    def test_wire_alias(self):
        import gzip,json
        item = json.loads(gzip.decompress((card.SOURCE.parent/card.SOURCES['tray']/'episodes.json.gz').read_bytes()))['records'][2]
        trial = gate.load(card.SOURCE/'plan.json')['panels']['tray']['development']['plan']['trials'][2]
        self.assertEqual(card.project('tray',trial,item)[0]['selected'],'ar')
        item['queries'][1]['reply']['choice'] = 'BASKET'
        with self.assertRaises(ValueError):
            card.project('tray',trial,item)

    def test_separate_host(self):
        import example_judge
        doc,batches = card.build()
        for name,challenge in batches.items():
            actual = example_judge.evaluate(challenge)
            expected = doc['panels'][name]
            self.assertEqual(gate.pin(actual),expected['answers'])
            self.assertTrue(gate.compare(challenge,expected['challenge'],actual)['ok'])
            def bad(case):
                _,tolerant,supported = example_judge.verdict(case)
                return case['report']=='DONE' if case['report'] else None,tolerant,supported
            broken = gate.compare(challenge,expected['challenge'],example_judge.evaluate(challenge,bad))
            self.assertFalse(broken['ok'])
            if name!='fixtures':
                self.assertEqual(broken['mismatch']['strict'],expected['controls']['believe_report']['wrong'])

    def test_duplicate_json(self):
        with TemporaryDirectory() as folder:
            p = Path(folder)/'bad.json'
            p.write_bytes(b'{"a": 1, "a": 2}')
            with self.assertRaises(ValueError):
                gate.load(p)


if __name__=='__main__':
    unittest.main()
