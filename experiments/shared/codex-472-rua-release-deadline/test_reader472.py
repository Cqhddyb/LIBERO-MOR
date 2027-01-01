"""Tests for opportunity counts, missing authority and the fixed public release."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import reader472 as r
from reader472 import d


class Opportunity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cells = d.originals()

    def test_archived(self):
        for end in (150,210):
            rows = []
            for x, _, _, units in self.cells:
                if end == x['end']:
                    w = d.clock.schedule(280,end,x['roundtrip_ns'],'lockstep')
                    rows.append(r.contrast(x,[r.baseline(u) for u in units],w))
            g = r.summarize(rows)
            self.assertEqual(g['strict_split'],16)
            self.assertEqual(g['selected']['strict'],int(end==210)*16)
            self.assertEqual(g['opposite']['strict'],int(end==150)*16)
            with self.assertRaises(ValueError):
                r.summarize(rows[:-1])
            with self.assertRaises(ValueError):
                r.summarize(rows[:-1]+rows[:1])

    def test_absent_not_wrong(self):
        rows = []
        # Exercise the aggregation boundary only. Not a physics intervention or performance estimate.
        for x, _, _, units in self.cells:
            if x['end']==210:
                w = d.clock.schedule(280,210,x['roundtrip_ns'],'full')
                self.assertEqual(w['remaining'],0)
                y = r.baseline(units[0])
                rows.append(r.contrast(x,[y,y],w))
                with self.assertRaises(ValueError):
                    r.contrast(x,[y,r.baseline(units[1])],w)
        g = r.summarize(rows)
        self.assertEqual(g['exhausted'],16)
        self.assertIsNone(g['selected_on_opportunities']['rate'])
        self.assertIsNone(g['eligible_split']['rate'])
        self.assertEqual(sum(g['delivered_pairs'].values()),0)
        rows[0]['strict_pair'] = 'neither'
        with self.assertRaises(ValueError):
            r.summarize(rows)

    def test_delivered_without_effect(self):
        x, _, _, units = self.cells[0]
        w = d.clock.schedule(280,x['end'],x['roundtrip_ns'],'quarter')
        y = r.baseline(units[0])
        z = dict(y,commands='z')
        rec = r.contrast(x,[y,z],w)
        self.assertTrue(rec['distinct_commands'])
        self.assertFalse(rec['different_physics'])
        self.assertFalse(rec['strict_split'])

    def test_early_difference(self):
        x, _, _, units = self.cells[0]
        w = d.clock.schedule(280,x['end'],x['roundtrip_ns'],'lockstep')
        y,z = [deepcopy(r.baseline(u)) for u in units]
        y['signals'][0][0] += 1
        with self.assertRaises(ValueError):
            r.contrast(x,[y,z],w)

    def test_changed_attestation(self):
        import gzip,json
        doc = json.loads(gzip.decompress((r.HERE/'treatments.json.gz').read_bytes()))
        plan = d.read(r.HERE/'plan.json')
        x = doc['units'][0]
        r.witness(plan['entries'][0],x,self.cells[0])
        for field in ('attested','replayed'):
            bad = deepcopy(x)
            bad['replay'][field] = '0'*64
            with self.assertRaises(ValueError):
                r.witness(plan['entries'][0],bad,self.cells[0])
        with self.assertRaises(ValueError):
            r.witness(plan['entries'][1],x,self.cells[0])

    def test_registered_card(self):
        report = r.example()
        self.assertEqual(report,d.read(r.HERE/'summary.json'))
        self.assertEqual(report['new_executions'],112)
        self.assertIn('n/a',r.text_card(report))
        self.assertIsNone(report['participant_score'])
        self.assertIsNone(report['online_pace'])


if __name__=='__main__':
    unittest.main()
