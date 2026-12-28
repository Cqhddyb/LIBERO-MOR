import copy
from pathlib import Path
import sys
import unittest

from counter248 import PREVIOUS, simulate, measure, read
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
from vla_diag_rua_camera_check import check_factory, RoleFrames, Frames


class Checks(unittest.TestCase):
    def test_both_services(self):
        for service,mode,n in [(Frames,'separate',232),(RoleFrames,'fanout',116)]:
            r = check_factory(service,mode)
            self.assertEqual((r['requests'],r['captures'],r['published'],r['physical_trials']),(464,n,232,0))

    def test_same_cost_wrong_image(self):
        class Alter(RoleFrames):
            def read(self,*args):
                result = super().read(*args)
                result[0,0,0] ^= 1
                return result
        with self.assertRaisesRegex(ValueError,'pixels'): check_factory(Alter,'fanout')

    def test_extra_sensor_call(self):
        class Extra(RoleFrames):
            def read(self,t,c,p):
                result = super().read(t,c,p)
                self._capture(c)
                return result
        with self.assertRaisesRegex(ValueError,'schedule'): check_factory(Extra,'fanout')

    def test_counters_not_claims(self):
        class Counter(RoleFrames):
            def read(self,*args):
                result = super().read(*args)
                self.hits += 1
                return result
        with self.assertRaisesRegex(ValueError,'counter'): check_factory(Counter,'fanout')

    def test_declared_mode(self):
        with self.assertRaisesRegex(ValueError,'schedule'): check_factory(Frames,'fanout')

    def test_development_analytic_count(self):
        result = measure('pilot')
        # Each camera has two first-reader and two other-reader requests per tick.
        # At the blackout only the wrist differs. Both first roles occur equally often.
        self.assertEqual(result['totals'],dict(requests=4*29*8,source_mismatch=4*29*4,same_pixels=4*2,
                                               extra_visible=4*28*2+2*2,missing_visible=4*28*2+2*2))
        for label,counts in result['by_camera_and_first_role'].items():
            full = label in ('agentview:planner','robot0_eye_in_hand:skill')
            n = 4*28 if label.startswith('agentview:') else 4*29
            self.assertEqual((counts['extra_visible'],counts['missing_visible']), (n,0) if full else (0,n))

    def test_sequence_anchor(self):
        pair = copy.deepcopy(read(PREVIOUS/'pilot.json')['pairs'][0])
        row = next(a for a in pair['arms'] if a['mode']=='fanout')
        row['views'][0][2] = '0'*64
        with self.assertRaisesRegex(ValueError,'sequence'): simulate(pair)


if __name__=='__main__':unittest.main()
