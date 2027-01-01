"""Regression on the five real closures and three non-scores. No issuance or replay."""
from copy import deepcopy
from pathlib import Path
import gzip
import json
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import missing431 as m
from missing431 import read,digest


class Missing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.card = read(m.CARD)
        cls.units = json.loads(gzip.decompress(m.BLOB.read_bytes()))

    def test_denominator(self):
        self.assertEqual(digest(self.card),'74f00d87f2ec8724cd30be1bbabb0f2e7027d73d901da3e76c25ffaa0cf71b13')
        self.assertEqual(digest(self.units),self.card['evidence'])
        self.assertEqual([r['strict'] for r in self.card['rows']], [True]*4+[False]+[None]*3)
        self.assertIsNone(self.card['overall_score'])
        self.assertEqual(m.bounds([True,None]),dict(n=2,unknown=1,lower=1,upper=2))
        for values in ([],[1],[None,0]):
            with self.assertRaises(ValueError):
                m.bounds(values)

    def test_misses(self):
        for i in (5,6,7):
            row = self.card['rows'][i]
            receipt = self.units[i]['receipt']
            self.assertEqual(m.unresolved(receipt,row['key'],i),self.units[i])
            with self.assertRaises(ValueError):
                m.unresolved(dict(receipt or {},key='x'),row['key'],i)
        with self.assertRaises(ValueError):
            m.p.summarize(self.card['rows'][:5])
        with self.assertRaises((KeyError,ValueError)):
            m.p.summarize(self.card['rows'])

    def test_accepted_prefix(self):
        for i,tick in enumerate((4,48)):
            a,b = self.units[i], self.units[i+2]
            self.assertEqual(m.p.compare(a,b)['first_schedule_difference'],dict(tick=tick,reason='hold'))
            x,y = a['trace']['rows'],b['trace']['rows']
            self.assertEqual(sum(r['writer']!='unasked' for r in x),13)
            self.assertEqual(sum(r['writer']!='unasked' for r in y),13)
            self.assertTrue(all(l['selected']==r['selected'] for l,r in zip(x[:13],y[:13],strict=True)))
            self.assertNotEqual(x[8]['packet'],y[8]['packet'])

    def test_contact_and_wait(self):
        z = self.units[4]['motion']['signals']
        self.assertEqual([i+1 for i,r in enumerate(z) if i>=260 and r[12]],list(range(261,266)))
        self.assertEqual(self.card['rows'][4]['failed'],['clear20'])
        totals = [m.independent.recount(u['trace']) for u in self.units[:5]]
        self.assertEqual(sum(t[0]['hold'] for t in totals),106)
        self.assertEqual(sum(t[1]['render'] for t in totals),99)
        self.assertEqual(sum(t[2]['hold'] for t in totals),28)
        trace = deepcopy(self.units[4]['trace'])
        trace['confirmed_ns'][40]=42*50_000_000
        with self.assertRaises(ValueError):
            m.independent.recount(trace)


if __name__=='__main__':
    unittest.main()
