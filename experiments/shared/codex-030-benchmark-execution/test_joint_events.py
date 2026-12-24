import hashlib
from itertools import groupby
import json
from pathlib import Path
import unittest

from joint_events import ANY_TOUCH, CARRY, FREE, HELD, INSIDE, LIFT, OTHER_HELD, TOUCH, summarize, trace


def rle(frames):
    return [[len(list(g)), x] for x, g in groupby(frames)]


CLEAR = INSIDE | FREE
FINGER = ANY_TOUCH | TOUCH
GRIP = [FINGER, FINGER, FINGER | HELD]
CARRIED = GRIP + [FINGER | HELD | LIFT | CARRY]


def case(frames, cell='original_A'):
    return trace(rle(frames), cell, horizon=len(frames))


class JointEventsTest(unittest.TestCase):
    def test_success_does_not_imply_carry(self):
        a = case(GRIP + [CLEAR] * 10)
        self.assertTrue(a['strict'])
        self.assertFalse(a['chain_strict'])
        self.assertEqual(summarize([a])['strict_outside_chain'], 1)

    def test_do_not_splice_attempts(self):
        a = case(CARRIED + [0] + GRIP + [CLEAR] * 10)
        b = case(CARRIED + [0] + [CLEAR] * 10)
        self.assertIsNone(a['times']['clear_after_carry'])
        self.assertTrue(b['chain_strict'])
        self.assertEqual(b['times']['clear_after_carry'], 6)
        self.assertEqual(summarize([a, b])['chain']['clear_after_carry'], {'k': 1, 'n': 2, 'rate': .5})

    def test_ambiguous_selection_and_redirection(self):
        other = case(GRIP[:2] + [GRIP[2] | OTHER_HELD] + [0] * 10)
        self.assertEqual(other['first'], 'other')
        b = [ANY_TOUCH | ((x & 127) << 7) for x in CARRIED]
        result = case(GRIP + [0] + b + [CLEAR << 7] * 10, 'swapped_B')
        self.assertEqual(result['first'], 'partner')
        self.assertEqual(summarize([result])['partner_first_then_strict'], 1)

    def test_lost_after_clear_and_collateral(self):
        x = case(CARRIED + [CLEAR] * 10 + [ANY_TOUCH | INSIDE])
        self.assertTrue(x['lost_strict'] and x['inside_last10_with_contact'])
        self.assertFalse(x['strict'])
        self.assertEqual(x['phase'], 'clear_not_maintained')

    def test_no_eligible_denominator_or_evidence(self):
        missing = trace(None, 'original_A', horizon=280)
        self.assertEqual(summarize([missing])['status'], 'unobserved')
        report = summarize([case([0]*10), missing])
        self.assertEqual(report['observed'], 1)
        self.assertIsNone(report['chain']['lift']['rate'])
        self.assertEqual(report['chain']['touch']['rate'], 0.)

    def test_bad_frame_and_missing_cut(self):
        for frames in ([FREE]*10, [CARRY]*10, [FINGER | HELD]*10, [TOUCH]*10, [0]*365):
            with self.assertRaises(ValueError):
                case(frames)
        with self.assertRaises(ValueError):
            trace([[9, 0]], 'original_B', horizon=10)

    def test_forced_prefix_cannot_be_credited_as_recovery(self):
        frames = [0] * 106 + CARRIED + [0] * 255
        checks = {str(t): dict(events=hashlib.sha256(json.dumps(rle(frames[:t])).encode()).hexdigest(),
                               height=.1 if t == 110 else 0.) for t in (36, 110, 130)}
        row = trace(rle(frames), 'original_A', horizon=365, drop_checkpoints=checks)
        self.assertEqual(row['first'], 'none')
        self.assertEqual(summarize([row])['recovery']['regrasp'], 0)
        checks['130']['height'] = .099
        with self.assertRaises(ValueError):
            trace(rle(frames), 'original_A', horizon=365, drop_checkpoints=checks)

    def test_archive_rebuild(self):
        from event_audit import audit
        expected = json.loads(Path(__file__).with_name('joint_events.json').read_bytes())
        self.assertEqual(audit(), expected)
