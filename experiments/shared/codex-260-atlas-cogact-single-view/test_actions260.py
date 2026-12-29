"""Generated replies, not CogACT outputs. No policy subprocesses or model assets."""
from copy import deepcopy
import json
import unittest

import actions260 as a


def example():
    result = [dict(interface=a.INTERFACE.copy(), file_sha256=a.ADAPTER)]
    for i in range(8):
        block = [[(i//2 % 2)/8, 0., 0., 0., (i % 2)/4, 0., -.03125] for _ in range(16)]
        result += [dict(reset=True), dict(ms=.5+i, chunk=block)]
    return result


def stream(rows):
    return b''.join(json.dumps(r).encode()+b'\n' for r in rows)


class Readback(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packets = a.messages()
        cls.req = b''.join(cls.packets)

    def parse(self, rows):
        return a.inspect(self.req, stream(rows), elapsed_ns=40_000_000)

    def test_lock(self):
        self.assertEqual(a.pin(a.locked()), '56e41bcd825cd05362b9734cca71f627a74ba29945ce8425ae4f3283adc68d23')
        self.assertEqual(len(self.req), 1573844)
        self.assertEqual(self.packets[:8], self.packets[8:])
        self.assertEqual(len(set(self.packets[1::2])), 4)
        self.assertNotIn(b'delegated', self.req)

    def test_crossed_pairs(self):
        raw = self.parse(example())
        self.assertTrue(raw['role_invariant'])
        self.assertEqual(raw['byte_matches'], dict(role=4, text=0, image=0))
        for tag, key in [('text', 'translation'), ('image', 'rotation')]:
            self.assertTrue(all(x['per_group'][key] == 16 for x in raw['comparisons'][tag]))
        self.assertEqual(len({row['request'] for row in raw['responses']}), 8)
        self.assertIsNone(raw['hardware_verified'])
        self.assertIsNone(raw['score'])
        self.assertEqual(raw['policy_episodes'], 0)

    def test_insensitive_valid(self):
        rows = example()
        for r in rows[2::2]:
            r['chunk'] = deepcopy(rows[2]['chunk'])
        self.assertEqual(self.parse(rows)['byte_matches'], dict(role=4, text=4, image=4))

    def test_changes_not_masked(self):
        rows = example()
        rows[10]['chunk'][15][6] = .03125
        raw = self.parse(rows)
        self.assertFalse(raw['role_invariant'])
        change = raw['comparisons']['role'][0]
        self.assertEqual(change['first_numeric'], [16, 7])
        self.assertEqual(change['per_group']['gripper'], 1)

    def test_signed_zero(self):
        rows = example()
        rows[10]['chunk'][0][2] = -0.
        raw = self.parse(rows)
        pair = raw['comparisons']['role'][0]
        self.assertFalse(raw['role_invariant'])
        self.assertTrue(pair['numeric_equal'])
        self.assertEqual(pair['signed_zero_changes'], 1)
        self.assertIsNone(pair['first_numeric'])

    def test_wrong_worker_and_reset(self):
        rows = example()
        rows[0]['interface']['wrist'] = True
        self.assertRaises(ValueError, self.parse, rows)
        rows = example()
        rows[1]['reset'] = 1
        self.assertRaises(ValueError, self.parse, rows)
        rows = example()
        rows[0]['file_sha256'] = '0'*64
        self.assertRaises(ValueError, self.parse, rows)

    def test_wrong_output(self):
        rows = example()
        for value in [1, None, True, 1.01, .1, float('nan'), float('inf')]:
            rows[2]['chunk'][6][2] = value
            self.assertRaises(ValueError, a.unpack, rows[2])
        row = example()[2]
        self.assertRaises(ValueError, a.unpack, dict(row, chunk=row['chunk'][:-1]))
        self.assertRaises(ValueError, a.unpack, dict(row, ms=-1.))
        self.assertRaises(ValueError, a.unpack, dict(row, extra=True))

    def test_wrong_or_extra_packets(self):
        raw = stream(example())
        for blob in (self.req[:-1], self.req+a.RESET, self.req.replace(b'left', b'LEFT')):
            self.assertRaises(ValueError, a.inspect, blob, raw, elapsed_ns=40_000_000)
        for blob in (raw[:-1], raw+b'{}\n', raw.replace(b'"ms":', b'"ms": 1.0, "ms":', 1)):
            self.assertRaises(ValueError, a.inspect, self.req, blob, elapsed_ns=40_000_000)
        self.assertRaises(ValueError, a.inspect, self.req, raw, elapsed_ns=20_000_000)


if __name__ == '__main__':
    unittest.main()
