"""Roster invariants, synthetic answers and failure cases only."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import exam251 as e
import host251 as h
from exam251 import api, digest, read, transfer


class Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, cls.texts = e.frozen()
        cls.plan = read(e.PAST/'plan.json')
        cls.src = e.source_only()

    def test_identity(self):
        self.assertEqual(digest(self.doc),'88be347994a38926099430a8f16d3c8eb7a5d9c3ab0ba5883e5ccca95b5ebdaf')
        self.assertEqual(api.coverage(self.doc),dict(test_requests=248,logical=1488,calls=1366,reuse=122,pilot=10,
            rest=1356,same_binding_payload=dict.fromkeys(api.ROLES,6),same_matched_misbound=52))
        for key, text in self.texts.items():
            self.assertEqual(key,h.pin(dict(text=text)))
            self.assertEqual(h.worker.unpack(api.packet(text)),text)
            self.assertFalse(any(x in text for x in (*api.ROLES,'main','living','study','kitchen','Molmo','TBD')))

    def test_source_only(self):
        exam = next(iter(transfer.source_keys(self.plan['routes'][0],1)))
        for s in (dict(self.src,**{exam:True}),dict(list(self.src.items())[1:])):
            with self.assertRaises(ValueError):
                api.schedule(self.plan,e.P,s)
        x = deepcopy(self.plan)
        for r in x['routes']:
            for g in r['groups']:
                g['starts'][1]['input'] = digest(g['starts'][1]['input'])
                g['starts'][1]['keys'] = [[digest(k) for k in pair] for pair in g['starts'][1]['keys']]
        self.assertEqual(api.schedule(x,digest(x),self.src)[1],self.texts)

    def test_binding(self):
        for item in self.doc['positions']:
            for role in api.ROLES:
                first, reverse = [self.texts[k].splitlines() for k in item[role]]
                for i in (0,1,4,7,8):
                    self.assertEqual(first[i],reverse[i])
                for i in (2,3,5,6):
                    prefix, rest = first[i].split(': A ')
                    a, b = rest.split(', B ')
                    self.assertEqual(reverse[i],f'{prefix}: A {b}, B {a}')

    def test_response_and_dedup(self):
        labels = dict.fromkeys(self.texts,'A')
        assigned = api.choices(self.doc,labels)
        self.assertTrue(all(x == [0,1] for row in assigned['choices'] for x in row.values()))
        labels.pop(next(iter(labels)))
        with self.assertRaises(ValueError):
            api.choices(self.doc,labels)
        d = deepcopy(self.doc)
        d['rest'].append(d['pilot'][0])
        with self.assertRaises(ValueError):
            api.coverage(d)

    def test_reject_evaluator_fields(self):
        text = next(iter(self.texts.values()))
        for raw in [api.encode(dict(text=text,room='study')),api.packet(text+'<role>'),api.packet(''),b'{}']:
            with self.assertRaises(ValueError):
                h.worker.unpack(raw)

    def test_gate_and_clock(self):
        record = dict(question=h.pin(dict(text=h.worker.SYNTHETIC)),local_ns=91,token_digest=digest('t'),
                      input_tokens=23,**h.worker.result(1.0,1.0))
        self.assertTrue(record['tie'] and record['letter']=='A')
        gate = dict(profile=h.worker.profile(),ids=[20,21],checks=[record,dict(record,local_ns=98)])
        code = h.gate(gate)
        key = self.doc['pilot'][0]
        fake = dict(gate=gate,order=digest([key]),calls=[dict(wait_ns=94,worker=dict(record,question=key))])
        self.assertEqual(h.verify(fake,[key],code),digest(fake))
        for change in ('local','duration','label','nan','gate'):
            obj = deepcopy(fake)
            row = obj['calls'][0]
            if change == 'local': row['worker']['local_ns'] = 0
            if change == 'duration': row['wait_ns'] = 90
            if change == 'label': row['worker']['letter'] = 'B'
            if change == 'nan': row['worker']['logits'] = [float('nan'),1.0]
            if change == 'gate': obj['gate']['ids'].reverse()
            with self.assertRaises(ValueError):
                h.verify(obj,[key],code)


if __name__ == '__main__':
    unittest.main()
