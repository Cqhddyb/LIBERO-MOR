import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / 'scripts'))
from vla_diag_fast_integrity import ObservedDecoder, digest


class Codec:
    """Synthetic branch harness. Full upstream codec is exercised in codec468.py."""
    def __init__(self):
        self.calls = 0
        self._paligemma_tokenizer = SimpleNamespace(decode=lambda x: x)
        bpe = SimpleNamespace(decode=lambda x: 'x' * x)
        self._fast_tokenizer = SimpleNamespace(bpe_tokenizer=bpe)

    def extract_actions(self, tokens, h, w):
        self.calls += 1
        out = np.zeros((h, w))
        if 'Action: ' in self._paligemma_tokenizer.decode(tokens[0]):
            try:
                size = len(self._fast_tokenizer.bpe_tokenizer.decode(tokens[1]))
                if size != 70:
                    raise ValueError
            except Exception:
                print('Error decoding tokens: (fake)')
        return out


class Integrity(unittest.TestCase):
    def setUp(self):
        self.inner = Codec()
        self.audit = ObservedDecoder(self.inner)
        self.action = np.zeros((10, 7), dtype=np.float32)

    def run_case(self, n):
        result = self.audit.extract_actions(('Action: ', n), 10, 7)
        self.assertEqual(result.tobytes(), np.zeros((10, 7)).tobytes())
        return self.audit.finish(self.action)

    def test_one_native_call_and_restoration(self):
        fn = self.inner._fast_tokenizer.bpe_tokenizer.decode
        pg = self.inner._paligemma_tokenizer.decode
        for n, status in [(70, 'decoded'), (0, 'coefficient_count'), (77, 'coefficient_count'),
                          (None, 'bpe_exception')]:
            _, r = self.run_case(n)
            self.assertEqual((r['status'], r['coefficients'], r['normalized_zero']), (status, n, True))
            self.assertIs(self.inner._paligemma_tokenizer.decode, pg)
            self.assertIs(self.inner._fast_tokenizer.bpe_tokenizer.decode, fn)
        self.assertEqual(self.inner.calls, 4)

    def test_signs_and_negative_zero(self):
        self.action[:, 6] = [-0., 0., 1., 3., -1., -2., .2, -.2, .99, -.99]
        self.action[0, 1] = 1.5
        expected = np.clip(self.action.copy(), -1., 1.)
        current, r = self.run_case(70)
        self.assertEqual(current.tobytes(), expected.tobytes())
        self.assertEqual(r['channels_clipped'], [0, 1, 0, 0, 0, 0, 2])
        self.assertEqual(r['ticks_clipped'], 3)
        self.assertEqual(r['nonzero_grip_ticks'], 8)
        self.assertEqual(r['native_sha256'], digest(self.action))
        self.assertNotEqual(r['native_sha256'], r['sent_sha256'])

    def test_skipping_or_reusing_event_rejected(self):
        self.run_case(70)
        with self.assertRaises(ValueError):
            self.audit.finish(self.action)
        with self.assertRaises(ValueError):
            self.run_case(70)
        self.assertEqual(self.inner.calls, 1)

    def test_overwriting_event_poisons_instance(self):
        self.audit.extract_actions(('none', 0), 10, 7)
        with self.assertRaises(ValueError):
            self.run_case(70)
        with self.assertRaises(ValueError):
            self.audit.finish(self.action)
        self.assertEqual(self.inner.calls, 1)

    def test_invalid_block(self):
        for a in [np.zeros((1, 7)), np.ones((10, 7), dtype='int32'), np.full((10, 7), np.nan),
                  np.full((10, 7), 1e130), np.full((10, 7), np.inf)]:
            watch = ObservedDecoder(Codec())
            watch.extract_actions(('none', 0), 10, 7)
            with self.assertRaises(ValueError):
                watch.finish(a)
            with self.assertRaises(ValueError):
                watch.finish(self.action)

    def test_unknown_branch(self):
        for result in [self.action, self.action + 1.]:
            def inconsistent(tokens, h, w):
                self.inner._paligemma_tokenizer.decode('none' if result.any() else 'Action: ')
                return result
            self.inner.extract_actions = inconsistent
            with self.assertRaises(ValueError):
                ObservedDecoder(self.inner).extract_actions(None, 10, 7)

    def test_published_collisions(self):
        report = json.loads((HERE/'calibration.json').read_bytes())
        self.assertEqual(report['statuses'], dict(decoded=9, missing_header=3, coefficient_count=6))
        self.assertEqual(report['paired_checks'], len(report['rows']))
        self.assertEqual((report['paired_checks'], report['real_policy_calls'], report['physical_trials']), (18, 0, 0))
        for i in range(3):
            rows = {x['case']: x for x in report['rows'] if x['state'] == i}
            self.assertEqual(set(rows), {'zero', 'no_header', 'empty', 'short', 'moderate', 'large'})
            for name, n, status in [('zero', 70, 'decoded'), ('no_header', None, 'missing_header'),
                                    ('empty', 0, 'coefficient_count'), ('short', 1, 'coefficient_count')]:
                row = rows[name]
                self.assertEqual((row['status'], row['coefficients'], row['normalized_zero']), (status, n, True))
                self.assertEqual(row['nonzero_ticks'], 10)
                self.assertEqual(row['nonzero_grip_ticks'], 10)
                for field in ('normalized_sha256', 'native_sha256', 'sent_sha256'):
                    self.assertEqual(row[field], rows['zero'][field])
            for name in ('moderate', 'large'):
                self.assertEqual(rows[name]['status'], 'decoded')
                self.assertFalse(rows[name]['normalized_zero'])
            self.assertEqual(rows['large']['ticks_clipped'], 10)


if __name__ == '__main__':
    unittest.main()
