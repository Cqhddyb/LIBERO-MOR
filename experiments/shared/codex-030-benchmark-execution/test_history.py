"""Checks for the offline paired history diagnostic. No stored images or model required."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import history_capture as capture
import history_probe as probe
from history_probe import anchors, sha, history as h


def sample(uid, good, flip=True):
    r = dict(id=str(uid))
    for c, held in zip(h.CASES, (True, not flip)):
        r[c] = dict(held=held)
        for m, success in zip(h.MODES, good):
            r[c][m] = {q:h.target(held == success, q) for q in h.ITEMS}
    return r


def synthetic(size):
    vlm, paths, old = anchors.prior(size)
    _, refs = capture.sources()
    histories = {k:sha(k.encode()) for k in refs}
    panels = {}
    for key, v in [(probe.BLANK, anchors.rules.GRAY)] + [
            (k+'/'+m, bytes([int(r['rgb'][:2], 16) if m == 'repeat' else i])*len(anchors.rules.GRAY))
            for i, (k, r) in enumerate(refs.items()) for m in h.MODES]:
        calls = []
        for q in h.ITEMS:
            answer = h.valid(q)[0]
            payload = anchors.rules.packet(h.TEXT[q], v)
            calls.append([q, sha(payload), answer, sha(answer.encode())])
        panels[key] = dict(views=probe.views(v), calls=calls)
    return dict(schema=probe.SCHEMA, vlm=vlm, source=anchors.PINS[size], questions=probe.PIN,
                histories=histories, panels=panels,
                controls=[old[k, q] for k in [anchors.GRAY, *sorted(paths)] for q in h.ITEMS])


class History(unittest.TestCase):
    def test_matched_spatial_budget(self):
        x = np.empty((3, 2, 256, 256, 3), np.uint8)
        x[:, 0] = np.array([1, 3, 255], np.uint8)[:, None, None, None]
        x[:, 1] = 77
        x[0, 0, 0, 0] = 4
        before = x.copy()
        a, b = (h.panels(x, m) for m in h.MODES)
        self.assertTrue(np.array_equal(x, before))
        self.assertEqual(b[0, ::128, ::128, 0].tolist(), [[1, 3], [255, 128]])
        self.assertEqual(a[0, ::128, ::128, 0].tolist(), [[255, 255], [255, 128]])
        self.assertTrue(np.array_equal(a[1], b[1]))
        self.assertTrue(np.all(b[1, :128] == 77))
        for bad in (x[:2], x.astype(float)):
            with self.assertRaises(ValueError):
                h.panels(bad, 'history')

    def test_pairs_not_questions(self):
        data = [sample(i, truth) for i, truth in enumerate(((0, 0), (0, 1), (1, 0), (1, 1)))]
        summary = h.score(data+[sample(4, (1, 1), False)])
        self.assertEqual(summary['repeat_to_history'], dict(both=1, gain=1, loss=1, neither=1))
        for out in summary['by_condition'].values():
            self.assertEqual(out['route_changed']['k'], 8)
            self.assertEqual(out['route_both_correct']['k'], 4)
            self.assertEqual(out['grip_both_correct']['k'], 2)
            self.assertEqual(out['stable_route_all_four']['k'], 1)
        self.assertIsNone(h.score(data)['by_condition']['history']['stable_route_all_four']['rate'])
        self.assertIsNone(h.score([sample(0, (1, 1), False)])['by_condition']['repeat']['route_changed']['rate'])

    def test_incomplete_versus_reject(self):
        data = [sample(0, (0, 1))]
        a = data[0]['slip']['history']
        a['hold_plate'] = 'maybe'
        out = h.score(data)['by_condition']['history']
        self.assertEqual(out['rejected'], 1)
        self.assertEqual(out['route_changed']['n'], 2)
        self.assertEqual(out['route_all_four']['k'], 0)
        with self.assertRaises(ValueError):
            h.score(data+data)
        del a['hold_plate']
        with self.assertRaises(ValueError):
            h.score(data)

    def test_capture_boundary(self):
        capture.attest_graphics('0 123 G 99\n1 456 C 9', 123)
        for p in ('0 123 G 0\n0 456 C 1', '1 123 G 0', '0 123 C 0'):
            with self.assertRaises(ValueError):
                capture.attest_graphics(p, 123)
        ref = deepcopy(next(iter(capture.sources()[1].values())))
        pair = np.zeros((2, 256, 256, 3), np.uint8)
        ref['rgb'] = sha(pair.tobytes())
        frames = {k:pair.copy() for k in capture.STEPS}
        stack = capture.check_replay(ref, ref, ref, ref, ref, frames, pair)
        self.assertEqual(len(stack), 3)
        with self.assertRaisesRegex(ValueError, 'physics'):
            capture.check_replay(ref, ref, ref, dict(ref, spot=None), ref, frames, pair)
        frames[70][0, 0, 0] = 1
        with self.assertRaisesRegex(ValueError, 'Decision frame'):
            capture.check_replay(ref, ref, ref, ref, ref, frames, pair)
        frames[71] = pair
        with self.assertRaisesRegex(ValueError, 'Time'):
            capture.check_replay(ref, ref, ref, ref, ref, frames, pair)

    def test_paired_receipts(self):
        a, b = (synthetic(size) for size in anchors.PINS)
        for report in probe.compare(a, b):
            self.assertEqual((report['calls'], report['controls'], report['new_episodes']), (51, 24, 0))
            self.assertEqual(report['scores']['truth_changed'], 3)
            self.assertEqual(report['scores']['by_condition']['history']['route_both_correct']['n'], 6)
            self.assertGreater(51, report['distinct_inputs'])
        c = deepcopy(b)
        c['panels']['gray']['calls'][0][1] = 'e'*64
        with self.assertRaisesRegex(ValueError, 'Gray'):
            probe.verify(c, '8b')
        k = next(k for k in b['panels'] if k.endswith('/history'))
        b['panels'][k]['calls'][0][1] = 'e'*64
        with self.assertRaisesRegex(ValueError, 'Different camera'):
            probe.compare(a, b)
        del a['panels'][k]
        with self.assertRaisesRegex(ValueError, 'Incomplete grid'):
            probe.verify(a, '2b')

    def test_duplicates_not_independent(self):
        a = synthetic('2b')
        k = next(k for k in a['panels'] if k.endswith('/repeat'))
        a['panels'][k[:-6]+'history'] = deepcopy(a['panels'][k])
        row = a['panels'][k[:-6]+'history']['calls'][0]
        row[2:] = ['NO', sha(b'NO')]
        result = probe.verify(a, '2b')
        self.assertEqual(result['conflicting_inputs'], 1)
        row[1] = '3'*64
        with self.assertRaisesRegex(ValueError, 'mapping'):
            probe.verify(a, '2b')
