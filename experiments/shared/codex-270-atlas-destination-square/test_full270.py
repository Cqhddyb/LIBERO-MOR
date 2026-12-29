"""Regress the full matched population, including failed controls."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from independent270 import HERE, count, digest, inputs, load, recount
from coverage270 import census


class Full(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.card = load(HERE/'card.json','1a7f56a702f1994aaba843c6efbba6ea4cc0d77b5597707a8521a6e94fcb6f75')

    def test_complete_denominators(self):
        card = self.card
        core = recount(True)
        self.assertEqual(core,card['core'])
        self.assertEqual(len(core['paired_slots']),160)
        self.assertTrue(set(core['square_slots'])<=set(core['paired_slots']))
        slots = card['slots_by_witness_count']
        self.assertEqual(sum(slots.values()),175)
        self.assertEqual(sum(int(k)*v for k,v in slots.items()),core['totals']['witnessed']+card['split_witnesses'])
        self.assertEqual(slots['4']*4,card['complete_requests'])
        self.assertEqual((card['policy_calls'],card['policy_score'],card['camera_intersection']),(0,None,None))

    def test_do_not_equate_native_strict_with_witness(self):
        jobs,rows,_,_ = inputs(True)
        outcomes = [count(i,j,r) for i,(j,r) in enumerate(zip(jobs,rows,strict=True))]
        self.assertEqual([i for i,f in enumerate(outcomes) if not f['witnessed']],self.card['missing_controls'])
        self.assertEqual(sum(f['strict'] and not f['supported'] for f in outcomes),3)
        self.assertEqual(sum(f['strict20'] is None for f in outcomes),13)
        self.assertEqual(sum(f['lost'] is True for f in outcomes),1)
        self.assertEqual(sum(f['lost'] is not None for f in outcomes),338)

    def test_count_unique_meanings_not_replays(self):
        c = load(HERE/'coverage.json','7d17fce7533827b3546c33f918b6601922ba742d30b57c55ee7a9eb3f2602bc1')
        self.assertEqual(c['source'],self.card['core']['receipts'])
        for key in ('requests','meanings','unmeasured_meanings','unmeasured_requests'):
            self.assertEqual(c['four_cells'][key],c['common_bin'][key]+c['split_bin'][key])
        self.assertEqual(c['four_cells']['meanings'],self.card['complete_meanings'])
        self.assertEqual(c['four_cells']['unmeasured_meanings'],38)
        self.assertIsNone(c['admitted_model_requests'])
        with self.assertRaises(ValueError):
            census([{'complete':True}])
