"""Check physical positives, partial failures, mixed clauses, score and identity edits."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from check489 import verify, contrast, recount, HERE, read, YELLOW
from proof489 import review


class TestReceipts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = verify()

    def test_recount(self):
        for batch in self.data.values():
            for row in batch:
                self.assertEqual(recount(row), row['result']['score'])

    def test_plates(self):
        plates = self.data['plates1-dev']+self.data['plates1-test']
        self.assertEqual([r['slot'] for r in plates], list(range(5)))
        self.assertEqual(len({r['handover'] for r in plates}), 5)
        for r in plates:
            s = contrast(r)
            self.assertTrue(s['strict'] and s['follow20'] and not s['old'])
            self.assertIsNone(s['bystander_tilt_without_finger'])

    def test_transfer_and_censoring(self):
        paths = self.data['oven5-dev'] + self.data['oven5-test']
        self.assertEqual([r['slot'] for r in paths],list(range(5)))
        self.assertEqual(len({r['handover'] for r in paths}), 5)
        for r in paths:
            s = contrast(r)
            self.assertEqual(s['same_steps'],35)
            self.assertTrue(s['strict'] and s['relaxed'] and not s['old'])
            self.assertIsNone(s['follow20'])
            self.assertFalse(s['bystander_tilt_without_finger'])
            self.assertTrue(r['result']['detail']['inside_before_close'])
            self.assertTrue(r['result']['detail']['loaded_then_subgoal_upright'])
        self.assertEqual(sum(len(b) for b in self.data.values()),14)

    def test_partial(self):
        s = contrast(self.data['oven2-dev'][0])
        self.assertEqual((s['first_steps'],s['second_steps'],s['same_steps']), (46,35,0))
        self.assertTrue(s['disjoint'] and s['bystander_tilt_without_finger'])
        self.assertFalse(s['strict'] or s['relaxed'] or s['other3'])
        t = contrast(self.data['oven4-dev'][0])
        self.assertEqual((t['first_steps'],t['second_steps'],t['same_steps']), (263,0,0))
        self.assertFalse(t['disjoint'] or t['strict'])

    def test_score(self):
        row = deepcopy(self.data['oven2-dev'][0])
        row['result']['score']['strict'] = True
        self.assertRaises(ValueError,recount,row)
        row = deepcopy(self.data['oven2-dev'][0])
        row['events']['upright'][YELLOW] = [[1,520]]
        self.assertRaises(ValueError,recount,row)

    def test_identity(self):
        name = 'plates1-test'
        doc = read(HERE/(name+'.json'))
        doc['rows'][0]['replay'] = 'b'*64
        self.assertRaises(ValueError,review,doc,name)
        doc = read(HERE/(name+'.json'))
        doc['rows'][0] = doc['rows'][1]
        self.assertRaises(ValueError,review,doc,name)


if __name__=='__main__':
    unittest.main()
