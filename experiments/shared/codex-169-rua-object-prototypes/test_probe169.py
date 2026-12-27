from copy import deepcopy
import unittest

import numpy as np

import probe169 as p
import worker169 as w

PIN='79053eb12b0d1c95b6c4f7b6e297c4c3feadd8a2a3599190ab94c7032bb7c98b'


class Prototypes(unittest.TestCase):
    def test_integer_reference(self):
        raw=b'\x00\x00\x01\x01'+np.random.default_rng(169).bytes(w.PAIR*5)
        self.assertEqual(w.predict(raw),p.independent(raw))
        other=bytearray(raw);other[4:4+w.PAIR]=other[-w.PAIR:]
        with self.assertRaises(ValueError):
            w.predict(bytes(other))
        with self.assertRaises(ValueError):
            w.predict(b'\x00'*4+raw[4:])

    def test_camera_and_tie(self):
        d=[[30,10],[5,35]]
        self.assertIsNone(p.prediction(d,'both'))
        self.assertEqual(p.prediction(d,'wrist'),p.p.OBJECTS[0])
        self.assertEqual(p.prediction(d,'front'),p.p.OBJECTS[1])

    def test_exposure(self):
        doc=p.frozen(PIN)
        self.assertEqual(len(doc['packets']),23)
        self.assertEqual([r['index'] for r in doc['entries'][:2]],[4,6])
        self.assertEqual(doc['entries'][-1]['rgb'],p.p.GRAY)
        self.assertFalse({tuple(r['rgb']) for r in doc['entries']} & set(map(tuple,doc['examples'])))
        self.assertEqual(doc['labels'],[0,0,1,1])

    def test_projection(self):
        rows=p.p.frozen()[0]['rows'][4:20]
        perfect=p.project(rows,[r['item'] for r in rows],'cream_cheese')
        self.assertEqual(perfect['projection'],p.p.fraction(8,8))
        self.assertEqual(perfect['gray']['n'],0)
        blank=p.project(rows,[None]*16,None)
        self.assertEqual(blank['ties'],16)
        self.assertEqual(blank['pairs']['n'],0)

    def test_integrity(self):
        doc=p.frozen(PIN)
        row=dict(key=doc['entries'][0]['key'],packet=doc['packets'][0],
                 result={'actual':[[5,1],[9,5]],'reversed':[[9,5],[5,1]]})
        p.verify(row,doc,0)
        for changed in (True,2**60,5.0,4):
            bad=deepcopy(row);bad['result']['actual'][0][0]=changed
            with self.assertRaises(ValueError):
                p.verify(bad,doc,0)
        with self.assertRaises(ValueError):
            p.verify(row,doc,1)
