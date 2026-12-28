from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

import card226 as c
import independent226 as other


class Pairing(unittest.TestCase):
    def test_singleton_excluded_not_erased(self):
        jobs = c.plan.locked()[0]
        flags = [dict(witnessed=n!=1) for n in range(120)]
        result = c.pairs(jobs,flags)
        self.assertEqual(result['graphs'],dict(neither=0,one=1,both=59))
        self.assertEqual(result['balanced_requests'],118)
        self.assertEqual(result['unconfirmed'],[1])
        self.assertIn(0,result['witnessed_indices'])
        self.assertNotIn(jobs[0]['slot'],result['accepted_slots'])
        self.assertEqual(result['both_surfaces'],14)
        self.assertEqual(result['balanced_semantics'],90)

    def test_no_confirmation_on_one_graph(self):
        jobs = c.plan.locked()[0]
        flags = [dict(witnessed=n>3) for n in range(120)]
        result = c.pairs(jobs,flags)
        self.assertEqual(result['graphs'],dict(neither=2,one=0,both=58))
        self.assertEqual(result['balanced_semantics'],88)
        bad = deepcopy(jobs)
        bad[0]['trace'] = jobs[2]['trace']
        self.assertRaises(ValueError,c.pairs,bad,flags)
        self.assertRaises(ValueError,c.pairs,jobs,flags[:-1])

    def test_no_partial_summary(self):
        docs = c.read(c.HERE/'pilot.json')
        self.assertRaises(ValueError,c.aggregate,docs[:-1])
        self.assertRaises(ValueError,c.aggregate,docs+docs)
        card = c.aggregate(docs)
        self.assertIsNone(card['summary'])
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)/'partial'
            self.assertRaises(ValueError,c.export,out,card)
            self.assertFalse(out.exists())

    def test_opportunity_not_a_failure(self):
        jobs = c.plan.locked()[0]
        row = c.read(c.HERE/'pilot.json')[0]
        for k in ('ap','br'):
            row['physical']['streams']['atoms'][k] = '0'*550+'3'*10
        row['replay'] = c.sha(c.encode(row['physical']))
        flags = c.run.inspect(0,row)
        self.assertEqual(other.count(0,jobs[0],row),flags)
        self.assertIsNone(flags['strict20'])
        doc = c.summarize(jobs,[flags],[0])
        self.assertEqual((doc['strict'],doc['strict20'],doc['followed']),(1,0,0))
