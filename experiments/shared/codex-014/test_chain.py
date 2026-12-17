"""Negative controls for the 012–014 public verification chain. Run without -O."""
import copy
import json
from pathlib import Path
import unittest

from verify14 import check_row, summarize
from physical import check_arms, distances, dropped
from summarize import check_point
from protocol12 import groups

ROOT = Path(__file__).resolve().parent.parent


def load(n, filename):
    return json.loads((ROOT / f'codex-0{n}' / 'dev' / filename).read_bytes())


class Verification(unittest.TestCase):
    def setUp(self):
        self.gold = load(11,'oracle-0-0-drop.json')['rows'][0]['checkpoints']['110']
        self.sensor = load(12,'smol-0-0.json')['rows'][0]
        self.point = self.sensor['checkpoints']['110']
        self.physical = load(13,'smol-0-0-original_A.json')['checkpoints']['110']
        self.feedback = load(14,'smol-0-0.json')['rows'][0]

    def test_reference_and_split(self):
        check_point(self.point, self.gold)
        check_arms(self.physical, self.point, 110)
        check_row(self.feedback, self.physical, self.sensor, 10)
        self.assertEqual(groups('dev'), [(0,0)])
        self.assertEqual(set(groups('diagnostic')), {(a,b) for a in range(3,7) for b in range(3)})

    def test_lag_wrong_camera(self):
        self.point['branches']['external']['changed'] = self.point['branches']['wrist']['changed']
        with self.assertRaises(AssertionError):
            check_point(self.point, self.gold)

    def test_different_clean_command(self):
        self.physical['arms']['clean']['sent'] = '0'*64
        self.physical['arms']['repeat']['sent'] = '0'*64
        with self.assertRaises(AssertionError):
            check_arms(self.physical, self.point, 110)

    def test_unexpected_physics_on_repeat(self):
        self.physical['arms']['repeat']['trace'] = '0'*64
        with self.assertRaises(AssertionError):
            check_arms(self.physical, self.point, 110)

    def test_drop_boundary(self):
        self.assertTrue(dropped(dict(contacts='33333000',descent_mm=50)))
        self.assertFalse(dropped(dict(contacts='33333100',descent_mm=80)))
        self.assertFalse(dropped(dict(contacts='33333000',descent_mm=49.99)))

    def test_distance_units(self):
        base = dict(mat=[1,0,0,0,1,0,0,0,1], xyz=[0]*3, grip=[0,0], target=[0]*3)
        rot = dict(base, mat=[0,1,0,-1,0,0,0,0,1], xyz=[0,.003,.004])
        self.assertAlmostEqual(distances(base,rot)['hand_deg'], 90)
        self.assertAlmostEqual(distances(base,rot)['hand_mm'], 5)

    def test_wrong_counterfactual(self):
        for key in ('prefix','next8','observed','shown','trace8','queue'):
            row = copy.deepcopy(self.feedback)
            row['paths']['C'][key] = ['0'*64]*5 if key in ('shown','observed') else '0'*64
            with self.subTest(key=key), self.assertRaises(AssertionError):
                check_row(row,self.physical,self.sensor,10)

    def test_paired_median_and_thresholds(self):
        # Median of differences is 2 mm. Difference of medians would be -1 mm.
        data = []
        for b,c in [(0,2),(4,3),(5,8)]:
            row = copy.deepcopy(self.feedback)
            for path,mm in [('B',b),('C',c)]:
                row['paths'][path]['endpoints']['8'].update(hand=[0,0,0],target=[0,0,mm/1000])
            data.append((row,False))
        result = next(summarize('smol', data))
        self.assertEqual(result['paired_C_minus_B_mm'], 2.)
        self.assertEqual((result['closer'],result['farther'],result['within_1mm']), (2,0,1))


if __name__ == '__main__':
    unittest.main()
