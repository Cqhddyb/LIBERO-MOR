import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import primitive337 as p


class PrimitiveTest(unittest.TestCase):
    def setUp(self):
        a = np.zeros((280, 7), dtype=np.float32)
        a[:140,6], a[140:,6] = -1,1
        self.models = {}
        for goal, s in [('ap',-1), ('ar',1)]:
            a[140:,1] = .2*s
            self.models[goal] = p.fit(a)

    @staticmethod
    def packet(y):
        pose = np.zeros(9, dtype='<f4')
        pose[1], pose[6] = y, 1
        return p.oc.Packet(p.TEXT['ap'], bytes(256*256*3), bytes(256*256*3), pose.tobytes())

    def test_motion_only_after_anchor_then_latched(self):
        upper, skill = p.Actor(self.models, True), p.Actor(self.models, False)
        for tick in range(0, 280, 10):
            packet = self.packet(.02 if tick == 150 else 0)
            digest, delegate, direct = upper(packet)
            other_digest, other = skill(packet)
            self.assertEqual(digest, other_digest)
            self.assertEqual(delegate, tick < 150)
            self.assertEqual(direct.dtype, np.float32)
            self.assertEqual(direct.shape, (10,7))
            self.assertEqual(direct.tobytes() == other.tobytes(), tick < 140)
            if tick in (150,160):
                self.assertTrue(np.allclose(direct[:,1], -.2/1.001 - (.08 if tick == 150 else 0)))
                self.assertTrue(np.allclose(other[:,1], .2/1.001))
        with self.assertRaises(ValueError):
            upper(packet)

    def test_threshold_and_window(self):
        for t,y in [(140,.01),(150,.005),(150,-.01),(210,.01)]:
            self.assertEqual(p.correction(t,y,-1), 0)
        self.assertEqual(p.correction(200,-.01,1), .04)

    def test_fit_and_requests(self):
        self.assertEqual([p.sign(self.models[k]) for k in p.EXAMPLES], [-1,1])
        with self.assertRaises(ValueError):
            p.fit(np.zeros((280,7), dtype=np.float32))
        for t in p.REQUESTS:
            self.assertEqual(p.generated(t)[0]['instruction'], p.TEXT['a'+t[1]])
