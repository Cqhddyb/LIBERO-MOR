"""Failure cases for the real-model receipt reader, not new inference."""
import copy
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import gate302 as g


class TestRealReceipt(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads((HERE/'gate.json').read_bytes())
        self.records = self.doc['records']

    def test_anchor(self):
        self.assertEqual(g.p.digest(self.doc),'fbaa42ea6e376f950233af0f36aaf35c7ad486fa443ce4f0df627667f5a9d37f')
        self.assertEqual(g.inspect(self.records),self.doc['checks'])
        self.assertTrue(self.doc['checks']['all_active'])
        self.assertIsNone(self.doc['checks']['score'])

    def test_tampering(self):
        for i,k,v in [(1,'before',[0,1]),(3,'native','a'*64),(4,'after',[0,60500]),(5,'commands','3'*64),
                      (6,'state',1),(7,'rgb',self.records[1]['rgb']),(8,'clip',36),(9,'elapsed_ns',0)]:
            rows = copy.deepcopy(self.records)
            rows[i][k] = v
            with self.assertRaises(ValueError):
                g.inspect(rows)
        with self.assertRaises(ValueError):
            g.inspect(self.records[:-1])

    def test_no_credit_if_sanitization_hides_input_change(self):
        self.records[-1]['commands'] = self.records[1]['commands']
        info = g.inspect(self.records)
        self.assertTrue(info['changed']['text']['native'])
        self.assertFalse(info['all_active'])
