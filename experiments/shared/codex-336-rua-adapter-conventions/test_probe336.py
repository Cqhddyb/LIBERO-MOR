from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import wire336 as w
from wire336 import probe as p


def pose_hook(edit):
    def read(obs):
        text, front, wrist, pose = p.reading(obs)
        return text, front, wrist, edit(pose.copy())
    return read


class TestAdapter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packets = tuple(w.observations())

    def check(self, read=p.reading, write=p.writing):
        return p.check(self.packets, read=read, write=write)

    def test_identity_and_sensors(self):
        doc = self.check()
        self.assertEqual(doc['status'], 'match')
        self.assertIsNone(doc['task_score'])
        for obs in self.packets:
            self.assertTrue(all(not x.flags.writeable for x in obs.arrays()))

    def test_missing_is_not_a_pass(self):
        for args in [(None, None), (None, p.writing), (p.reading, None)]:
            self.assertEqual(self.check(*args)['status'], 'incomplete')
        self.assertEqual(self.check(None, w.permute_write)['status'], 'mismatch')
        with self.assertRaises(ValueError):
            p.check(self.packets[:2])

    def test_cameras_swapped_bgr_or_stale(self):
        def switch(obs):
            a, b, c, d = p.reading(obs)
            return a, c, b, d
        def flip(obs):
            a, b, c, d = p.reading(obs)
            return a, b[:, :, ::-1], c[::-1], d
        for fn in (switch, flip):
            for r in self.check(fn)['inputs']:
                self.assertEqual(r['differences'], ['front', 'wrist'])
        rows = self.check(lambda _: p.reading(self.packets[0]))['inputs']
        self.assertFalse(rows[0]['differences'])
        self.assertIn('instruction', rows[1]['differences'])
        self.assertIn('wrist', rows[2]['differences'])

    def test_unit_norm_wrong_order(self):
        def reorder(x):
            x[3:7] = x[[6, 3, 4, 5]]
            self.assertAlmostEqual(float(np.linalg.norm(x[3:7])), 1., places=6)
            return x
        doc = self.check(pose_hook(reorder))
        self.assertFalse(doc['read_exact'])
        self.assertTrue(all(not row['same_rotation'] for row in doc['inputs']))
        self.assertEqual(doc['inputs'][1]['differences'], ['qx', 'qy', 'qz', 'qw'])

    def test_antipodes_equal_rotation_not_bytes(self):
        def opposite(x):
            x[3:7] *= -1
            return x
        doc = self.check(pose_hook(opposite))
        self.assertFalse(doc['read_exact'])
        self.assertTrue(all(row['same_rotation'] for row in doc['inputs']))

    def test_fingers_and_units(self):
        def convert(x):
            x[:3] *= 1000
            x[-2:] = x[[8, 7]]
            return x
        diff = self.check(pose_hook(convert))['inputs'][0]['differences']
        self.assertEqual(diff, ['x', 'y', 'z', 'finger0', 'finger1'])

    def test_typed_fields_and_fault_containment(self):
        for fn in (lambda _: None, lambda _: 1/0, pose_hook(lambda x: x[:-1]), pose_hook(lambda x: x.astype(float)),
                   pose_hook(lambda x: np.full_like(x, np.nan))):
            row = self.check(fn)
            self.assertFalse(row['read_exact'])
            self.assertTrue(row['write_exact'])

    def test_bad_commands(self):
        for fn in (lambda x: x[:-1], lambda x: x.astype(float), lambda x: x*2,
                   lambda x: np.full_like(x, np.inf), lambda x: np.full_like(x, np.nan), lambda x: None):
            doc = self.check(write=fn)
            self.assertFalse(doc['write_exact'])
            self.assertEqual(doc['outputs'][0]['error'], 'command_schema')

    def test_temporal_and_channel_changes(self):
        for fn, label in [(w.permute_write, 'dx'), (lambda x: x[::-1], 'dx'),
                          (lambda x: x * np.array([1]*6+[-1], np.float32), 'gripper')]:
            h = self.check(write=fn)['outputs'][0]
            self.assertEqual(h['first_numeric'], dict(tick0=0, channel=label))
        doc = self.check(write=lambda x: np.rint(x*127)/127)
        self.assertTrue(all(x['differing_values']['gripper'] > 0 for x in doc['outputs']))

    def test_signed_zero(self):
        def convert(x):
            a = x.copy()
            a[a == 0] = 0.
            return a
        doc = self.check(write=convert)
        self.assertFalse(doc['write_exact'])
        self.assertEqual(doc['outputs'][0]['first_bits'], dict(tick0=3, channel='dz'))
        self.assertIsNone(doc['outputs'][0]['first_numeric'])

    def test_writable_alias_and_errors(self):
        def edit(x):
            x.flags.writeable = True
            return x
        doc = self.check(write=edit)
        self.assertTrue(all(x == {'error':'hook_error'} for x in doc['outputs']))
        self.assertTrue(doc['read_exact'])

    def test_independent_sides_expose_cancellation(self):
        result = w.audit()
        self.assertIsNone(result['task_score'])
        for role in ('upper', 'skill'):
            rows = result['roles'][role]
            self.assertEqual([rows[k]['matches'] for k in ['00', '10', '01', '11']], [3, 0, 0, 3])
            self.assertEqual(rows['00']['reply_digests'], rows['11']['reply_digests'])
            self.assertEqual(rows['10']['reply_digests'], rows['01']['reply_digests'])
            self.assertEqual(rows['11']['status'], 'mismatch')
            self.assertFalse(rows['11']['input_exact'] or rows['11']['command_exact'])


if __name__ == '__main__':
    unittest.main()
