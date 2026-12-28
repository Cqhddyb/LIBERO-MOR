"""In-memory old receipts and synthetic packets only; no model calls."""
from copy import deepcopy
import unittest
from unittest.mock import patch

import exam243 as x


class TestInventory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec,cls.qs,cls.wires = x.frozen()

    def test_same_questions_different_worker(self):
        panel = x.e.frozen()[0]
        for key in ('visible','crossover','packets','pilot','rest','reuse','first_pair'):
            self.assertEqual(self.spec[key],panel[key])
        self.assertNotEqual(self.spec['worker']['model'],panel['worker']['model'])
        self.assertNotEqual(self.spec['prior'],panel['prior'])
        self.assertEqual((len(self.wires),len(self.qs)),(906,780))
        self.assertEqual(set(self.spec['reuse']),set(self.wires)&set(x.prior()[0]))
        self.assertEqual(set(self.qs),set(self.wires)-set(x.prior()[0]))
        self.assertFalse(set(self.spec['pilot'])&set(self.spec['rest']))

    def test_old_packets_must_match_their_original_answers(self):
        answers,calls = x.prior()
        changed = deepcopy(answers)
        changed[self.spec['reuse'][0]]['packet'] = '0'*64
        with patch.object(x,'prior',return_value=(changed,calls)):
            self.assertRaises(ValueError,x.schedule)

    def test_decoder(self):
        self.assertEqual(x.worker.unpack(x.worker.worker.synthetic())[0],0)
        raw_rgb = x.api.api.GRAY
        key = x.e.sha(raw_rgb)
        menus = set()
        for q in self.qs.values():
            if q['rgb']!=[key,key]:
                continue
            raw = x.api.api.payload(q,{key:raw_rgb})[:-1]
            self.assertEqual(x.worker.unpack(raw)[:3],x.e.worker.unpack(raw)[:3])
            menus.add(q['text'].split(': ')[-1])
        self.assertEqual(len(menus),6)

    def test_gate(self):
        gate = x.read(x.recovery.HERE/'8b-gate.json')['gate']
        self.assertRaises(ValueError,x.gate,gate,self.spec['worker'])
        gate['profile'] = deepcopy(self.spec['worker'])
        self.assertEqual(x.gate(gate,self.spec['worker']),x.recovery.GATE)
        gate['checks'][1]['tokens']+=1
        self.assertRaises(ValueError,x.gate,gate,self.spec['worker'])

    def test_receipt_binding(self):
        old = x.old.test.load('8b','pilot')[0]
        original = x.e.prior()
        doc = deepcopy(old)
        doc.pop('model')
        spec = dict(self.spec,pilot=[r['question'] for r in doc['rows']])
        doc['roster'] = x.pin(spec)
        doc['gate']['profile'] = deepcopy(spec['worker'])
        with patch.object(x,'frozen',return_value=(spec,original['questions'],original['packets'])):
            self.assertEqual(x.verify('pilot',doc),x.pin(doc))
            for k in ('rows','calls'):
                changed = deepcopy(doc)
                changed[k].reverse()
                self.assertRaises(ValueError,x.verify,'pilot',changed)
            changed = deepcopy(doc)
            changed['gate']['profile'] = x.e.worker.profile()
            self.assertRaises(ValueError,x.verify,'pilot',changed)
            changed = deepcopy(doc)
            changed['calls'][0]['local_ns'] = changed['rows'][0]['wait_ns']+1
            self.assertRaises(ValueError,x.verify,'pilot',changed)
        self.assertRaises(ValueError,x.verify,'pilot',doc)
