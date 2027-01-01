"""Gate logic only. Never use a parameter, SDK or accelerator."""
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import gate468 as g
from gate468 import p


class Decoder:
    def __init__(self):
        self._paligemma_tokenizer = SimpleNamespace(decode=str)
        self._fast_tokenizer = SimpleNamespace(bpe_tokenizer=SimpleNamespace(decode=lambda _: 'a'*70))

    def extract_actions(self, key, h, w):
        if 'Action: ' not in self._paligemma_tokenizer.decode(key):
            return np.zeros((h,w), np.float32)
        self._fast_tokenizer.bpe_tokenizer.decode(key)
        return np.full((h,w), float(key[8:]), np.float32)


class Fake:
    def __init__(self, audit, constant=False, fallback=False):
        self.audit = audit
        self.constant = constant
        self.fallback = fallback
        self.calls = 0

    def infer(self, data):
        self.calls += 1
        code = 1 if self.constant else 1+int(p.fingerprint(data)[:4],16)%999
        value = 'no action' if self.fallback else 'Action: '+str(code/1000.)
        raw = self.audit.extract_actions(value,10,7)
        raw[0,0], raw[-1,6] = 1.25, -0.
        self._rng = [self._rng[0]+1,self._rng[1]+1]
        return dict(actions=raw)


def artificial(constant=False, fallback=False, stop_after=15):
    plan = g.protocol()
    todo, ledger = g.issued(plan), []
    decoder = p.integrity.ObservedDecoder(Decoder())
    actor = Fake(decoder,constant,fallback)
    def consume(key):
        if len(ledger)>=stop_after:
            raise ValueError('stop')
        if todo[len(ledger)]!=key or key in ledger:
            raise ValueError('wrong reservation')
        ledger.append(key)
    consume(plan['service'])
    with TemporaryDirectory() as d, patch.dict(os.environ,{'VLA_FAST_AUDIT':str(Path(d).resolve()/'journal')}), \
            patch.object(p,'load',return_value=(actor,lambda seed:[0,seed],decoder)):
        worker = p.Policy()
        result = g.process(plan,worker,lambda:list(actor._rng),consume)
        if actor.calls!=8 or ledger!=todo:
            raise AssertionError('incomplete fixture')
        return result


class Gate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = g.protocol()
        cls.result = artificial()

    def test_inputs(self):
        self.assertEqual(self.plan, json.loads((g.HERE/'gate_plan.json').read_bytes()))
        self.assertEqual(len(set(g.issued(self.plan))),15)
        self.assertEqual(len({r['ref']['input'] for r in self.plan['requests']}),6)
        for i in [0,1]:
            x,y = (self.plan['requests'][i+j] for j in [0,2])
            self.assertEqual(x['ref']['input'], y['ref']['input'])
            self.assertNotEqual(x['key'],y['key'])

    def test_wire(self):
        checks = g.verify(self.plan,self.result['records'])
        self.assertTrue(checks['interface_passed'])
        self.assertEqual(checks['clipped_ticks'],8)
        self.assertFalse(checks['authorized'])
        self.assertIsNone(checks['score'])

    def test_constant_not_admitted(self):
        self.assertFalse(artificial(constant=True)['checks']['interface_passed'])

    def test_fallback_not_admitted(self):
        result = artificial(fallback=True)['checks']
        self.assertFalse(result['interface_passed'])
        self.assertEqual(result['branches'],{'missing_header':8})

    def test_bad_seed_chain(self):
        x = deepcopy(self.result['records'])
        x[1]['before'] = [0,p.SEED]
        with self.assertRaises(ValueError):
            g.verify(self.plan,x)

    def test_missing_repeat(self):
        x = deepcopy(self.result['records'])
        for rows in (x[:-1], x[:2]+x[:2]+x[4:], x[::-1]):
            with self.assertRaises(ValueError):
                g.verify(self.plan,rows)

    def test_journal_binding(self):
        for field,bad in [('coefficients',0), ('nonzero_ticks',11), ('channels_clipped',[0]*7),
                          ('status','fallback'), ('sent_sha256','a'*64)]:
            x = deepcopy(self.result['records'])
            x[4]['event'][field] = bad
            with self.subTest(field=field), self.assertRaises(ValueError):
                g.verify(self.plan,x)

    def test_repeat_disagrees(self):
        x = deepcopy(self.result['records'])
        x[2]['event']['normalized_sha256'] = '3'*64
        self.assertFalse(g.verify(self.plan,x)['interface_passed'])

    def test_stopped_before_issue(self):
        with self.assertRaisesRegex(ValueError,'stop'):
            artificial(stop_after=4)

    def test_zero_sign(self):
        raw = np.ones((10,7),np.float32)
        sent = raw.copy()
        sent[-1,6] = -0.
        raw[-1,6] = 0.
        with self.assertRaisesRegex(ValueError,'wire'):
            g.verify_block(raw,sent,self.result['records'][0]['event'])


if __name__=='__main__':
    unittest.main()
