"""Offline rejection controls against the published stopped pair. No simulation."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tail367 as tail


class Tail(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prior = tail.originals()

    def test_prefix(self):
        self.assertEqual(len(self.prior), 11)
        pair = self.prior[-1]
        self.assertEqual(tail.recount(pair, 10)['exclusions'], ['unequal_robot0_eye_in_hand'])
        self.assertRaises(ValueError, tail.audit.recount_group, pair, 10, tail.PLAN)
        self.assertEqual(len(set(tail.TAIL)), 85)
        self.assertFalse(set(range(11)) & set(tail.TAIL))
        self.assertRaises(ValueError, tail.collect, None, 10, None, None, None)
        self.assertRaises(ValueError, tail.panel, self.prior)

    def test_reject_motion_or_image_evidence_drift(self):
        d = deepcopy(self.prior[-1])
        d['arms'].append(self.prior[0]['arms'][0])
        self.assertRaises(ValueError, tail.recount, d, 10)
        for f, v in (('end', tail.pin('drift')), ('reset', tail.pin('drift')), ('side_um', 185000)):
            d = deepcopy(self.prior[-1])
            d['screens'][0]['start'][f] = v
            self.assertRaises(ValueError, tail.recount, d, 10)
        for f, v in (('pixels', [1, 1, 1]), ('mask', tail.pin('mask')), ('rgb', {})):
            d = deepcopy(self.prior[-1])
            d['screens'][0][f] = v
            self.assertRaises(ValueError, tail.recount, d, 10)
        self.assertRaises(ValueError, tail.rejected, self.prior[0]['screens'])

    def test_rejected_pair_is_not_physical_failure(self):
        extra = []
        for i in tail.TAIL:
            d = deepcopy(self.prior[-1])
            d['index'] = i
            extra.append(d)
        result, csv = tail.panel(self.prior+extra)
        self.assertEqual(result['totals']['status']['rejected'], 86)
        self.assertEqual(result['totals']['controls'], 30)
        self.assertEqual(len(csv.splitlines()), 193)
        self.assertEqual(len({len(r.split(b',')) for r in csv.splitlines()}), 1)
        self.assertTrue(csv.splitlines()[-1].endswith(b','*11))
        self.assertRaises(ValueError, tail.panel, self.prior+extra[:-1]+[extra[-2]])


if __name__ == '__main__':
    unittest.main()
