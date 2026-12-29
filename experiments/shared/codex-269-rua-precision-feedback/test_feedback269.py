from copy import deepcopy
import itertools
import unittest

import numpy as np
import run269 as r
from plan269 import build, controls, pin, locked, run
from vla_diag_rua_feedback import ARMS, compare_wires, paired


class Matches(unittest.TestCase):
    def test_all_patterns(self):
        rows = {str(i): dict(zip(ARMS, bits)) for i, bits in enumerate(itertools.product((False, True), repeat=3))}
        out = paired(list(reversed(rows)), rows)
        self.assertEqual(list(out['patterns'].values()), [1]*8)
        self.assertEqual(out['counts'], dict.fromkeys(ARMS, 4))
        self.assertEqual(out['feedback_vs_frozen'], dict(lost=2, gained=2))
        self.assertEqual(out['restoration_rate'], .5)

    def test_no_opportunity(self):
        out = paired(['x'], {'x': dict.fromkeys(ARMS, True)})
        self.assertIsNone(out['restoration_rate'])
        self.assertEqual(out['lost_when_frozen'], 0)

    def test_gains_are_not_rescues(self):
        out = paired(['x'], {'x': dict(reference=False, frozen=False, feedback=True)})
        self.assertEqual((out['restored'], out['gained_only_with_feedback']), (0, 1))

    def test_no_imputation(self):
        valid = dict.fromkeys(ARMS, True)
        for keys in ([], ['x', 'x'], ['x', 'y'], ['y'], [' ']):
            self.assertRaises(ValueError, paired, keys, {'x': valid})
        for value in (1, 0, None, 'true', np.bool_(True)):
            self.assertRaises(ValueError, paired, ['x'], {'x': dict(valid, feedback=value)})
        self.assertRaises(ValueError, paired, ['x'], {'x': dict(valid, extra=False)})

    def test_budget(self):
        p = r.order('pilot')
        self.assertEqual(pin(p), '752d49a0aad21c49a4a5f68395c2715636fde578b2bb5d28dcf5e76130bc9f2c')
        q = r.order('rest', '1'*64)
        self.assertEqual((len(p['keys']), len(q['keys'])), (8, 152))
        self.assertEqual(p['keys'] + q['keys'], [k['key'] for k in locked()[0]])
        self.assertEqual(len(set(p['keys'] + q['keys'])), 160)
        self.assertRaises(ValueError, r.order, 'rest')
        self.assertRaises(ValueError, r.order, 'pilot', 'a'*64)
        self.assertRaises(ValueError, r.group, True)

    def test_readback_bound(self):
        proof = deepcopy([v['proof'] for v in locked()[0]])
        self.assertRaises(ValueError, build, proof[::-1])
        proof[0]['first_wire'] += 1
        self.assertRaises(ValueError, build, proof)

    def test_prior_not_new(self):
        row = controls()['q7'][0]
        self.assertRaises(ValueError, r.validate, 1, dict(key=locked()[0][1]['key'], physical=row['physical'],
                                                        replay=row['replay']))


class Transport(unittest.TestCase):
    def setUp(self):
        self.x = np.zeros((6, 7), dtype='<f4')
        self.x[1:, 1] = .03
        self.x[:, -1] = -0.
        self.u = self.x.copy()
        self.u[2, 1] = .04
        self.u[4, 1] = .5

    def pair(self, x, u):
        return compare_wires(x, run.transport(x, 'q7'), u, run.transport(u, 'q7'), 'q7')

    def test_rounding_can_hide_feedback(self):
        row = self.pair(self.x, self.u)
        self.assertEqual((row['residual']['first'], row['first_servo'], row['first_wire']), (2, 3, 5))
        self.u[4] = self.x[4]
        self.assertIsNone(self.pair(self.x, self.u)['first_wire'])
        self.assertIsNone(self.pair(self.x, self.x)['first_servo'])

    def test_causality(self):
        for i in (0, 1):
            y = self.u.copy()
            y[i, 0] = .1
            self.assertRaises(ValueError, self.pair, self.x, y)

    def test_gripper_zero_sign(self):
        self.u[3, -1] = 0.
        self.assertRaises(ValueError, self.pair, self.x, self.u)

    def test_wrong_transport(self):
        self.assertRaises(ValueError, compare_wires, self.x, run.transport(self.x, 'q127'), self.u,
                          run.transport(self.u, 'q7'), 'q7')

    def test_reject_malformed(self):
        y = self.u.copy()
        y[2, 2] = np.nan
        for u in (self.u.astype('f8'), self.u[1:], self.u[:0], self.u[:, :-1], y):
            self.assertRaises(ValueError, compare_wires, self.x, self.x, u, u, 'q7')


if __name__ == '__main__':
    unittest.main()
