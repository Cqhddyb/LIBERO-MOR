"""No simulator. Exercise physical report rejection and both real feedback functions on invented inputs."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import feedback333 as f
from feedback333 import oc, pin
from example333 import Display, LogicalClock


def packet(z):
    raw = Display().observe()
    raw['robot0_eef_pos'][2] = z
    return oc.observe(f.TEXT, raw)


class Feedback(unittest.TestCase):
    def test_two_independent_references(self):
        upper, skill = f.Servo(True), f.Servo(False)
        a, b, c = packet(.9), packet(.92), packet(1.)
        self.assertTrue(upper(a)[1])
        self.assertFalse(upper(b)[1])
        self.assertTrue(upper(a)[1])
        self.assertAlmostEqual(float(skill(b)[1][0,2]), .06)
        np.testing.assert_array_equal(skill(c)[1][:, 2], np.full(10, -.08, np.float32))
        self.assertAlmostEqual(float(upper(b)[2][0,2]), -.032, places=6)

    def test_lazy_sensor_pair_no_privileged_access(self):
        raw = Display().observe()
        hits = []
        view = f.DecisionView(raw, lambda: hits.append(1) or raw)
        self.assertIs(view[oc.INPUTS[2]], raw[oc.INPUTS[2]])
        self.assertEqual(hits, [])
        with self.assertRaisesRegex(ValueError, 'unavailable'):
            _ = view['evaluator_only']
        self.assertEqual(oc.observe(f.TEXT, view), oc.observe(f.TEXT, raw))
        self.assertEqual(oc.observe(f.TEXT, view), oc.observe(f.TEXT, raw))
        self.assertEqual(hits, [1])

    def test_time_of_change(self):
        a = [[0.,0.,0.]]*280
        b = a[:10] + [[0.,.001,0.],[0.,0.,.002]] + a[12:]
        series = f.separation(a, b)
        left = ['a']*280
        right = ['a']*10 + ['b']*270
        card = f.compare(left, right, series, 10)
        self.assertEqual(card, dict(first_state_difference=10, state_differences=270,
                         first_over_mm=11, peak_mm=2., final_mm=0.))
        with self.assertRaisesRegex(ValueError, 'before command'):
            f.compare(left, right, series, 11)
        series[1] = True
        with self.assertRaisesRegex(ValueError, 'scalar distances'):
            f.compare(left, right, series, 10)

    def test_no_claim_from_equal_history(self):
        x = ['a']*280
        row = f.compare(x, x, [0]*280, 280)
        self.assertIsNone(row['first_state_difference'])
        self.assertIsNone(row['first_over_mm'])

    def test_mismatched_applied_actions(self):
        tape = np.zeros((280,7), np.float32)
        states = ['0'*64]*280
        summary = dict(states_sha256=pin(states), end=states[-1], actuation=None,
                       commands_sha256=sha256(tape.tobytes()).hexdigest())
        f.evidence(summary, states, [[0]*3]*280, tape)
        tape[-1, -1] = -0.
        with self.assertRaisesRegex(ValueError, 'wrong tape'):
            f.evidence(summary, states, [[0]*3]*280, tape)


class Component(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = Display()
        with tempfile.TemporaryDirectory() as tmp:
            tape, cls.wire = oc.execute(tmp, f.enrollment(), 'hybrid', f.TEXT, d.observe(), d.step,
                                        f.Servo(True), f.Servo(False), clock=LogicalClock())
        cls.initial = cls.wire['rows'][0]['packet']
        states = ['f'*64]*280
        terminal = dict(horizon=280, goal_maintained=False, touch_first=None, grasp_first=None,
                        strict_first=None, followed=False, strict20=None, strict=False,
                        terminal_contact_steps={}, other_run3=False)
        physical = dict(states_sha256=pin(states), end=states[-1], actuation=None,
                        commands_sha256=sha256(tape.tobytes()).hexdigest(),
                        endpoint=dict(predicates=dict(ap=False)), process=dict(protocol='atlas-process-v1',
                        terminal=terminal, quality=dict(tolerant=False), targets_released=True,
                        collateral=dict(minimal_effect=True, contact_ticks=0)))
        ev = f.evidence(physical, states, [[0]*3]*280, tape)
        cls.fixture = dict(online=ev, replay=pin(ev), capture_ns=[1]*28, initial_packet=cls.initial,
                           reset=f.RESET_SEAL)

    def setUp(self):
        self.row = deepcopy(self.fixture)

    def inspect(self):
        return f.component(self.wire, self.row, self.initial)

    def test_consistent_record(self):
        self.assertIsNone(self.inspect()['strict20'])

    def test_unpaired_replay(self):
        self.row['replay'] = '0'*64
        with self.assertRaisesRegex(ValueError, 'replay differs'):
            self.inspect()

    def test_missing_gt_followup_not_false(self):
        self.row['online']['physical']['process']['terminal']['strict20'] = False
        self.row['replay'] = pin(self.row['online'])
        with self.assertRaisesRegex(ValueError, 'follow-up'):
            self.inspect()

    def test_evidence_from_other_arm(self):
        self.row['online']['action_trace'] = 'b'*64
        self.row['replay'] = pin(self.row['online'])
        with self.assertRaisesRegex(ValueError, 'unbound action'):
            self.inspect()

    def test_cannot_charge_camera_twice(self):
        self.row['capture_ns'][0] = self.wire['rows'][0]['ns']['packet']+1
        with self.assertRaisesRegex(ValueError, 'camera charge'):
            self.inspect()

    def test_wrong_start(self):
        self.row['initial_packet'] = 'b'*64
        with self.assertRaisesRegex(ValueError, 'handover'):
            self.inspect()


if __name__ == '__main__':
    unittest.main()
