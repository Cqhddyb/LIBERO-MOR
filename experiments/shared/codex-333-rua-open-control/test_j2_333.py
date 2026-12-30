"""Audit on invented control paths. No MuJoCo, cache probe, trial or actor service."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pair_j2_333 as audit
import run_j2_333 as run
from pair_j2_333 import fb, oc, j2, pin, encode
from example333 import Display, LogicalClock


class ResetAdmission(unittest.TestCase):
    def test_two_qualified_starts(self):
        doc = j2.read(audit.HERE/'j2_start.json')
        self.assertEqual(j2.verify(doc, audit.BASE)['participant_calls'], 0)
        doc['runs'][1]['packet'] = '3'*64
        with self.assertRaisesRegex(ValueError, 'different processes'):
            j2.verify(doc, pin(doc))

    def test_no_prior_reset_substitution(self):
        doc = j2.read(audit.HERE/'j2_start.json')
        doc['profile'] = j2.reset.PROFILE
        with self.assertRaisesRegex(ValueError, 'commitment'):
            j2.verify(doc, pin(doc))

    def test_short_cache_and_long_key(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)/('x'*120)
            with self.assertRaisesRegex(ValueError, 'cache root too long'):
                run.paths(root)
            self.assertFalse(root.exists())
        keys = {audit.ticket(tag)['key'] for tag in audit.ORDER}
        self.assertEqual(len(keys), 8)
        self.assertTrue(all(len(k) == 64 for k in keys))

    def test_guard_counts_utf16(self):
        # A supplementary-plane character takes two Windows path units.
        with patch.object(Path, 'resolve', lambda p: p):
            self.assertEqual(j2.cache_guard(Path('\U0001f9ea'*55)), 110)
            with self.assertRaisesRegex(ValueError, 'cache root too long'):
                j2.cache_guard(Path('\U0001f9ea'*56))

    def test_failed_short_probe(self):
        rows = [[n, 'FileNotFoundError'] for n in j2.LENGTHS]
        with self.assertRaisesRegex(ValueError, 'preflight'):
            j2.check_lengths(rows)


class Tracking(unittest.TestCase):
    def test_no_crossing_is_not_recovery(self):
        data = audit.tracking([1_000_000]*280)
        for k in ('first_over_mm', 'back10_end', 'later_outside'):
            self.assertIsNone(data[k])

    def test_window_last_and_later_loss(self):
        data = audit.tracking([0]*10+[1_000_001]+[1]*10+[1_500_000]+[0]*258)
        self.assertEqual((data['first_over_mm'], data['back10_end'], data['later_outside']), (10,20,True))
        self.assertEqual(data['ticks_over_mm'], 2)
        self.assertIsNone(audit.tracking([0]*270+[1_000_001]+[1]*9)['back10_end'])

    def test_tap_restores_even_after_an_exception(self):
        class Native:
            def step(self, packet):
                return dict(robot0_eef_pos=packet), None, None, None
        native = Native()
        native.robots = [SimpleNamespace(_ref_joint_pos_indexes=[2,1])]
        native.sim = SimpleNamespace(data=SimpleNamespace(_data=SimpleNamespace(qpos=[0.,.2])))
        before = native.step
        with self.assertRaisesRegex(ValueError, 'after'):
            with run.observe_steps(native) as (xyz, joint):
                native.step(np.zeros(3))
                self.assertEqual((xyz, joint), ([[0,0,0]],[.2]))
                raise ValueError('after')
        self.assertEqual(native.step, before)
        self.assertNotIn('step', vars(native))


class Artificial(Display):
    def __init__(self, dose):
        super().__init__()
        self.dose = dose
        self.height = 0.
        self.xyz, self.states, self.joint = [], [], []

    def observe(self):
        raw = super().observe()
        raw['robot0_eef_pos'][2] += self.height
        return raw

    def step(self, action):
        self.height += float(action[2])*.02
        if self.ticks == 10:
            self.height -= .003*self.dose
        self.ticks += 1
        self.xyz.append([0.,0.,self.height])
        self.states.append(pin([self.ticks, self.height]))
        self.joint.append(self.height)
        return self.observe()


def invented():
    doc = dict(schema=audit.SCHEMA, trials=[], distances_nm={}, joint_rad={})
    paths = {}
    with TemporaryDirectory() as tmp:
        for tag in audit.ORDER:
            request = audit.ticket(tag)
            dose = request['dose']
            d = paths[tag] = Artificial(dose)
            tape, wire = oc.execute(tmp, request['registration'], request['arm'], j2.TEXT, d.observe(), d.step,
                                    fb.Servo(True), fb.Servo(False), clock=LogicalClock())
            term = dict(horizon=280, goal_maintained=False, terminal_contact_steps={}, strict=False,
                        strict_first=None, followed=False, strict20=None, other_run3=False,
                        touch_first=None, grasp_first=None)
            atoms = dict.fromkeys(('ap','ar','bp','br'), False)
            phys = dict(states_sha256=pin(d.states), end=d.states[-1],
                        commands_sha256=sha256(tape.tobytes()).hexdigest(),
                        process=dict(protocol='atlas-process-v1', terminal=term, quality=dict(tolerant=False),
                                     targets_released=True, collateral=dict(contact_ticks=0,minimal_effect=True)),
                        endpoint=dict(window=['0'*10]*4, predicates=atoms, supported=atoms, language=None),
                        actuation=dict(ticks=280, substeps=25, triggers=list(range(11,17)), mode='shoulder',
                                       J2_modulations=150, push_substeps=0, force_y_N=0., max_abs_requested_Nm=1.,
                                       max_abs_sent_Nm=.8 if dose else 1., max_abs_torque_delta_Nm=.2 if dose else 0.))
            ev = run.trace(phys, d.states, d.xyz, d.joint, tape)
            doc['trials'].append(dict(tag=tag, start=audit.BASE, wire=wire, camera_ns=[1]*28,
                                      online=ev, replay=pin(ev)))
    for a,b in audit.pairs():
        x,y = paths[a],paths[b]
        doc['distances_nm'][a+'_'+b] = fb.separation(x.xyz, y.xyz)
        if a[0] != b[0]:
            doc['joint_rad'][a[1]] = [abs(u-v) for u,v in zip(x.joint[:20], y.joint[:20], strict=True)]
    return doc


class PairedReader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = invented()

    def setUp(self):
        self.doc = deepcopy(self.fixture)

    def read(self):
        first = self.doc['trials'][0]['wire']['rows'][0]['packet']
        with patch.object(audit, 'baseline', return_value={'packet': first}):
            return audit.verify(self.doc, pin(self.doc))

    def change_physics(self, key, field, value):
        trial = self.doc['trials'][0]
        trial['online']['physical'][key][field] = value
        trial['replay'] = pin(trial['online'])

    def test_separate_motion_and_command(self):
        self.assertLess(len(encode(self.doc)), 1_000_000)
        card = self.read()
        self.assertIsNone(card['score'])
        self.assertEqual(len(card['comparisons']), 16)
        for role in 'ABCD':
            row = card['comparisons']['Z'+role+'_H'+role]
            self.assertTrue(row['effective_j2'])
            self.assertEqual((row['first_state_difference'], row['first_over_mm']), (10,10))
            self.assertEqual(row['first_changed']['applied'], 20)
            self.assertEqual(row['first_changed']['packet'], 20)

    def test_sham_dose_must_not_apply_real_loss(self):
        self.change_physics('actuation', 'max_abs_sent_Nm', .8)
        with self.assertRaisesRegex(ValueError, 'wrong J2 dose'):
            self.read()

    def test_incomplete_window(self):
        self.change_physics('actuation', 'J2_modulations', 149)
        with self.assertRaisesRegex(ValueError, 'window'):
            self.read()

    def test_goal_must_come_from_br(self):
        self.change_physics('endpoint', 'window', ['0'*10]*3+['3'*10])
        with self.assertRaisesRegex(ValueError, 'wrong primary goal'):
            self.read()

    def test_must_not_exclude_a_failure(self):
        self.doc['trials'].pop()
        with self.assertRaisesRegex(ValueError, 'missing'):
            self.read()

    def test_must_not_replace_replay(self):
        self.doc['trials'][1]['replay'] = '0'*64
        with self.assertRaisesRegex(ValueError, 'unpaired replay'):
            self.read()

    def test_reject_pretrigger_motion(self):
        self.doc['distances_nm']['ZA_HA'][9] = 1
        with self.assertRaisesRegex(ValueError, 'before command'):
            self.read()

    def test_reject_pretrigger_joint(self):
        self.doc['joint_rad']['B'][9] = 1.e-12
        with self.assertRaisesRegex(ValueError, 'pre-trigger'):
            self.read()

    def test_different_actuator_is_not_an_excuse_for_different_early_packets(self):
        left, right = self.doc['trials'][0], self.doc['trials'][5]
        right['wire']['rows'][1]['packet'] = '0'*64
        with self.assertRaisesRegex(ValueError, 'first two queries'):
            audit.cross(left, right, self.doc['joint_rad']['A'], self.doc['distances_nm']['ZA_HA'])


if __name__ == '__main__':
    unittest.main()
