"""Recount the published evidence, including failures with a fresh self-consistent seal."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import read341 as a


class Receipt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = a.old.load(a.HERE/'physical.json.gz')

    def test_original(self):
        data = a.verify(self.doc,'bd39c8d3c6d8bd66b5b0d28e3e9375cee70f3a44d0542c3018a889918f02f408')
        self.assertEqual(data,a.read(a.HERE/'card.json'))
        self.assertEqual(data['totals']['returned'],143)
        self.assertEqual(data['totals']['camera_pairs'],224)
        self.assertTrue(all(not c['strict'] and not c['tolerant'] and c['strict20'] is None
                            for c in data['trials'].values()))
        self.assertIsNone(data['participant_score'])

    def test_refusals(self):
        for case in ('missing','nonce','epoch','channel','cost','replay','delivery','grip'):
            doc = deepcopy(self.doc)
            r = doc['trials'][0]
            stamp = r['record']['reads'][3]
            if case=='missing':
                doc['trials'].pop()
            elif case=='nonce':
                r['nonce'] = doc['trials'][1]['nonce']
            elif case=='epoch':
                stamp['images'][1]['stamp']['tick'] -= 10
            elif case=='channel':
                stamp['images'][1]['rgb'] = stamp['images'][0]['rgb']
            elif case=='cost':
                stamp['camera_ns'] = r['wire']['rows'][3]['ns']['packet']+1
            elif case=='replay':
                r['replay'] = '0'*64
            elif case=='delivery':
                r['record']['delivered']['observations'][1]['state'] = '0'*64
            else:
                r['events']['contact']['butter_1'] = '0'*280
            with self.subTest(case=case), self.assertRaises(ValueError):
                a.verify(doc,a.pin(doc))
