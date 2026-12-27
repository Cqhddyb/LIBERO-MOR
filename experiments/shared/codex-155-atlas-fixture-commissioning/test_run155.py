from copy import deepcopy
import unittest

import numpy as np
import run155 as r
from run155 import dev, motion


class Commission(unittest.TestCase):
    def test_limits_and_withdrawal(self):
        for i, (s, _, op, _) in enumerate(dev.roster()):
            row = r.reference()[i]
            start = np.array(row['marks']['tcp'])
            plan = list(motion.targets(op, s.side, row, start))
            self.assertEqual(len(plan), 280)
            here = start, np.array(row['marks']['orientation'])
            for target in plan:
                u = motion.command(target, here)
                self.assertEqual(u.dtype, np.float32)
                self.assertLessEqual(np.max(abs(u)), 1.)
                here = target[:2]
            for step in plan[-10:]:
                np.testing.assert_allclose(step[0], plan[-11][0])

    def test_switched_request(self):
        rows = deepcopy(r.reference())
        rows[0], rows[7] = rows[7], rows[0]
        with self.assertRaises(ValueError):
            dev.verify(rows)

    def sample(self):
        event = dict(truth='0'*10+'1'*10, contact='0'*9+'1'+'0'*10, max_mm=2., max_deg=1.,
                     unrequested=dict(middle=.0, bottom=.0, knob=.0))
        return dict(states='a'*64, joints='b'*64, commands='c'*64, clear='1'*9+'0'+'1'*10,
                    events=event, q_end=[-.15,.01,.01,-.001])

    def score(self, sample):
        return r.recount(('open_top', 'on'), ('open_top',), sample, 20)

    def test_contact_must_precede_achievement(self):
        data = self.sample()
        self.assertTrue(self.score(data)['witness'])
        data['events']['contact'] = '0'*20
        self.assertTrue(self.score(data)['task']['terminal'])
        self.assertFalse(self.score(data)['witness'])

    def test_still_touching_or_collateral(self):
        data = self.sample()
        data['clear'] = '0'*11+'1'*9
        self.assertFalse(self.score(data)['witness'])
        data = self.sample()
        data['events']['unrequested']['middle'] = .011
        self.assertFalse(self.score(data)['witness'])

    def test_contradictions(self):
        data = self.sample()
        data['clear'] = '1'*20
        with self.assertRaises(ValueError):
            self.score(data)
        data = self.sample()
        data['q_end'][0] = .001
        with self.assertRaises(ValueError):
            self.score(data)
