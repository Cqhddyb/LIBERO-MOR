"""Opt-in motion events; the two historical smoke rows remain unchanged."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / 'scripts'))
import vla_diag as v
from motion_trace import motion_trace, receipt, track
from vla_diag_motion import motion_report, target_summary


def one(masks, heights=None, distances=None, **kw):
    h = len(masks)
    pos = list(zip(distances or [0]*h, [0]*h, heights or [.035]*h))
    return track(masks, pos, 0, [True]*h, **kw)


class MotionTests(unittest.TestCase):
    def test_hold_lift_move_clear_thresholds(self):
        masks = [3, 3, 3, 3, 3, 1, 0, 0, 0]
        a, = one(masks, distances=[.05, .05, 0, .04999, .05, .05, .05, .05, .05])['attempts']
        self.assertEqual([a[k] for k in ('grasp','lift','transport','break_step','clear3')], [3, 3, 5, 6, 9])
        self.assertTrue(a['goal_at_clear3'])
        self.assertIsNone(one(masks, heights=[.034999]*9)['attempts'][0]['lift'])
        x = one([3]*4, heights=[0, 0, .04, .02], distances=[0, 0, 0, .05])
        self.assertIsNone(x['attempts'][0]['transport'])

    def test_censored_break_reacquisition_and_shift(self):
        x = one([3]*3+[0, 0]+[3]*4+[0, 0, 0], distances=[0]*4+[.08]*8)
        a, b = x['attempts']
        self.assertEqual((a['clear3'], b['grasp'], b['transport'], b['clear3']), (None, 8, None, 12))
        self.assertNotIn('regrasp_after_clear', target_summary(x, 12))
        y = one([3]*6, distances=[0]*3+[.08]*3, shift=4)
        self.assertTrue(y['attempts'][0]['censored_by_shift'])
        self.assertNotIn('transport', target_summary(y, 6))
        self.assertFalse(one([3, 3, 3, 3], shift=3)['attempts'])

    def test_forced_overlap_and_short_opportunity(self):
        masks = [3]*4+[0]*3+[3]*4
        x = one(masks, distances=[0]*3+[.05]*8, slip=4)
        self.assertTrue({'regrasp_after_clear', 'forced_path'} <= target_summary(x, len(masks)))
        self.assertNotIn('unforced_path', target_summary(x, len(masks)))
        y = one(masks[:6], distances=[0]*3+[.05]*3)
        self.assertTrue({'short_followup','transport'} <= target_summary(y, 6))
        self.assertNotIn('carried_clear', target_summary(y, 6))

    def test_multi_target_alternation_ties_and_finite(self):
        xyz = np.zeros((6, 2, 3))
        contacts = [{'a':3}, {'b':3}, {'a':3}]+[{'a':3, 'b':3}]*3
        def trace():
            return motion_trace(['a', 'b'], [0, 0], xyz, contacts, [False]*6, {})
        x, y = trace()['targets']
        self.assertEqual((x['attempts'][0]['grasp'], y['attempts'][0]['grasp']), (5, 6))
        contacts[2] = {'a':1, 'b':1}
        x, y = trace()['targets']
        self.assertNotEqual(x['touch'], y['touch'])
        self.assertEqual([t['attempts'][0]['grasp'] for t in (x, y)], [6, 6])
        xyz[5, 1, 0] = np.nan
        with self.assertRaises(ValueError):
            trace()

    def test_legacy_abstention_and_path_outside_success(self):
        card = v.rebuild(HERE / 'smoke')
        rows = [json.loads(line) for line in (HERE / 'smoke/episodes.jsonl').read_bytes().splitlines()]
        self.assertEqual(motion_report(rows, card)['status'], 'not_observed')
        rows[0]['motion'] = dict(targets=[one([0]*300)])
        with self.assertRaises(ValueError):
            motion_report(rows, card)
        sub = motion_report(rows[:1], card)['by_probe']['s0']
        self.assertEqual(sub['episodes']['strict_without_any_path'], 1)
        self.assertIsNone(sub['requested_targets']['lift_given_grasp']['rate'])

    def test_cpu_receipt_binds_actions_goal_contact_and_score(self):
        src = HERE / 'smoke'
        rows = [json.loads(line) for line in (src / 'episodes.jsonl').read_bytes().splitlines()]
        meta, rep = [json.loads((src / name).read_bytes()) for name in ('run.json','replay.json')]
        for r, cpu in zip(rows, rep['replays']):
            h = r['score']['horizon']
            r['motion'] = motion_trace(r['primary_targets'], [0], np.zeros((h, 1, 3)), [{}]*h, [False]*h, {})
            cpu['motion_sha256'] = receipt(r, r)
        for k in ('instruction', 'executed_actions_sha256', 'terminal_state_sha256'):
            self.assertNotEqual(receipt(rows[0], rows[0]), receipt(dict(rows[0], **{k:'c'*64}), dict(rows[0], **{k:'c'*64})))
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            v.save(d / 'replay.json', rep)
            meta['replay_sha256'] = v.digest(d / 'replay.json')
            def check(items):
                data = ''.join(json.dumps(r)+'\n' for r in items).encode()
                (d/'episodes.jsonl').write_bytes(data)
                meta['ledger_sha256'] = hashlib.sha256(data).hexdigest()
                (d/'run.json').write_text(json.dumps(meta), encoding='utf8')
                v.rebuild(d)
            check(rows)
            for key in ('trace', 'score', 'omit'):
                items = deepcopy(rows)
                if key == 'trace':
                    items[0]['motion']['trace_sha256'] = '8'*64
                elif key == 'score':
                    items[1]['score']['strict'] = True
                else:
                    del items[1]['motion']
                with self.assertRaisesRegex(ValueError, 'motion receipt'):
                    check(items)

    def test_real_rerun_identity_and_disjoint_events(self):
        def read(root):
            return [json.loads(line) for line in (root / 'episodes.jsonl').read_bytes().splitlines()]
        here = HERE / 'motion_smoke'
        rows = read(here)
        for a, b in zip(read(HERE / 'smoke'), rows, strict=True):
            self.assertEqual(set(a) | {'motion'}, set(b))
            for k in a.keys() - {'replan_latencies_ms'}:
                self.assertEqual(a[k], b[k])
        doc = motion_report(rows, v.rebuild(here))['by_probe']
        for probe in ('s0', 'C2_rebind'):
            e = doc[probe]['episodes']
            self.assertIs(type(e['strict']['k']), int)
            self.assertIs(type(e['strict_given_all_paths']['n']), int)
        self.assertEqual(doc['s0']['episodes']['strict_without_any_path'], 1)
        self.assertEqual(doc['C2_rebind']['episodes']['strict_then_terminal_loss'], 1)
        self.assertEqual(doc['C2_rebind']['episodes']['paths_all_targets'], 1)
