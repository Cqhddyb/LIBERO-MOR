"""Synthetic fault injection for transform verification (no OpenPI needed)."""
from copy import deepcopy
from pathlib import Path
import os
import sys
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import preflight468 as f


class Bytes:
    @staticmethod
    def encode(text, *, add_bos):
        return [1] * int(add_bos) + list(text.encode())


class Contract(unittest.TestCase):
    def setUp(self):
        self.norm = {'state': {'mean': [0.]*8, 'std': [1.]*8}, 'actions': {'mean': [.25]*7, 'std': [.5]*7}}
        self.base = f.case('base', self.norm)
        self.ref = f.prediction(self.base, self.norm, Bytes)

    def test_pins(self):
        f.p.verify_code()
        f.c.fixed(Path(f.p.__file__), f.ADAPTER, True)
        f.c.fixed(f.HERE/'calibration.json', f.CALIBRATION, True)

    def test_offline(self):
        env = dict(CUDA_VISIBLE_DEVICES='', JAX_PLATFORMS='cpu', HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
        for k in env:
            with patch.dict(os.environ, {**env, k: '0'}), self.assertRaisesRegex(ValueError, 'CPU offline'):
                f.require_offline()

    def test_changes(self):
        baseline = f.verify_packet(self.ref, self.ref)
        for key, changes in f.CHANGES.items():
            obs = f.case(key, self.norm)
            self.assertEqual(1, sum(not np.array_equal(obs[k], v) for k, v in self.base.items()))
            packet = f.prediction(obs, self.norm, Bytes)
            actual = f.verify_packet(packet, packet)
            self.assertEqual(sorted(k for k in baseline if baseline[k] != actual[k]), changes)
            state = f.p.observation(obs)['observation/state']
            self.assertTrue(np.array_equal(state.astype(float)/(1. + 1e-6), packet['state']))

    def test_packet_tampering(self):
        for key in f.FIELDS:
            packet = deepcopy(self.ref)
            if key == 'image_mask':
                packet[key][f.VIEWS[2]] = False
            elif key == 'image':
                packet[key][f.VIEWS[0]] = packet[key][f.VIEWS[1]]
            else:
                packet[key][-1] = 1
            with self.subTest(key=key), self.assertRaises(ValueError):
                f.verify_packet(packet, self.ref)

    def test_grip_not_absolute(self):
        state = np.arange(1, 9, dtype=np.float32)
        normalized = np.ones((10, 7))
        a = f.expected_actions(normalized, state, self.norm)
        np.testing.assert_allclose(a[0, :6], .750001 + np.arange(1, 7) * 1.000001)
        np.testing.assert_allclose(a[:, 6], .750001)

    def test_commands_and_receipts(self):
        raw = np.full((10, 7), -.25)
        raw[2, 6] = 1.2
        data, sent = {'actions': raw}, raw.clip(-1., 1.).astype(np.float32)
        ref = dict(status='decoded', coefficients=70, normalized_sha256='digest', normalized_zero=False)
        event = dict(**ref, native_sha256=f.p.integrity.digest(raw), sent_sha256=f.p.integrity.digest(sent),
                     ticks_clipped=1, channels_clipped=[0]*6 + [1], nonzero_grip_ticks=10, nonzero_ticks=10)
        f.verify_actions(data, data, sent, raw, event, ref)
        for i in range(3):
            bad, out, rec = deepcopy(data), sent.copy(), event.copy()
            if i == 0:
                bad['actions'][0, 6] *= -1
            elif i == 1:
                out[0, 0] = 0
            else:
                rec['status'] = 'missing_header'
            with self.subTest(i=i), self.assertRaises(ValueError):
                f.verify_actions(data, bad, out, raw, rec, ref)
