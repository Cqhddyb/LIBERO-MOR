"""Verify public data only; run after the matched panel has been released."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read339 as audit
from read339 import HERE, pin, read


class Receipts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = audit.load(HERE/'physical.json.gz')
        cls.card = read(HERE/'card.json')

    def test_full_receipt_and_frozen_card(self):
        self.assertEqual(audit.verify(self.raw,self.card['seal']),self.card)
        self.assertEqual(sum(self.card['fixed_to_direct']['strict'].values()),4)
        self.assertIsNone(self.card['participant_score'])

    def test_resealed_corruption(self):
        for key in ('frame','choice','distance','grant','contact','replay','clock','repeat','order','missing'):
            with self.subTest(key=key):
                doc = deepcopy(self.raw)
                rows = doc['trials']
                row = rows[0]
                if key == 'frame':
                    row['choice']['front'] = 'a'*64
                if key == 'choice':
                    row['choice']['upper'] = 'ar' if row['choice']['upper']=='ap' else 'ap'
                if key == 'distance':
                    row['choice']['distances'][0] += 1
                if key == 'grant':
                    rows[1]['wire']['grants'][0]['remaining'] += 1
                if key == 'contact':
                    row['events']['contact'].popitem()
                if key == 'replay':
                    row['replay'] = '1'*64
                if key == 'clock':
                    row['camera_ns'][0] = row['wire']['rows'][0]['ns']['packet']+1
                if key == 'repeat':
                    rows[1] = rows[0]
                if key == 'order':
                    rows.reverse()
                if key == 'missing':
                    rows.pop()
                with self.assertRaises(ValueError):
                    audit.verify(doc,pin(doc))
