"""No simulator. Falsify terminal-only scoring and accidental clock shortcuts."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from read389 import group, screen, task, VIEWS

GAPS = [90000, -90000]


def trace(a=10, b=40):
    rows = []
    for t in range(1, 561):
        row = [0]*16
        row[14] = 7
        for j, when in enumerate((a, b)):
            if t >= when:
                row[4*j] = GAPS[j]
                row[15] |= 1 << j
            if t == when:
                row[12] |= 1 << j
        rows.append(row)
    return rows


def score(rows, first=0):
    return task.score(rows, GAPS, first)


class Process(unittest.TestCase):
    def test_order_and_windows(self):
        for a, b in ((10, 31), (300, 400), (400, 300), (80, 540)):
            rows = trace(a, b)
            own, wrong = score(rows, int(b < a)), score(rows, int(a < b))
            self.assertTrue(own['strict'] and own['low_impact'])
            self.assertEqual(own['first_ready'], min(a,b)+20)
            self.assertTrue(wrong['premature'] and wrong['released20'] and wrong['nominal20'])
            self.assertFalse(wrong['low_impact'])
        self.assertFalse(score(trace(b=30))['strict'])
        self.assertFalse(score(trace(b=541))['strict'])

    def test_touch_or_move_before_release(self):
        for col, v in ((12, 2), (4, 10001), (5, -10001)):
            r = trace()
            r[0][col] = v
            s = score(r)
            self.assertTrue(s['premature'] and s['relation20'] and s['released20'])
            self.assertFalse(s['strict'])

    def test_lost_then_restored(self):
        for col, v in ((0, 0), (1, 20001), (12, 1), (14, 6)):
            r = trace()
            r[72][col] = v
            s = score(r)
            self.assertTrue(s['released20'] and s['ordered'] and s['lost_first'])
            self.assertEqual(s['events'][0]['first_breach'], 73)
            self.assertFalse(s['low_impact'])

    def test_reference_contact_and_damage(self):
        for n in (1, 2, 3):
            r = trace()
            for row in r[:n]:
                row[12] = 4
            self.assertEqual(score(r)['low_impact'], n <= 2)
            self.assertFalse(score(r)['strict'])
        for col, v in ((8, -10001), (11, 10001), (6, 5001), (7, 10001)):
            r = trace()
            r[150][col] = v
            self.assertFalse(score(r)['low_impact'])

    def test_teleport_idle_or_incomplete(self):
        r = trace()
        r[9][12] = 0
        self.assertFalse(score(r)['strict'])
        for r in (trace(600, 600), trace(10, 600)):
            self.assertFalse(score(r)['relation20'] or score(r)['strict'])
        for col, v in ((12, 2), (14, 3), (5, 20001)):
            r = trace()
            r[-20][col] = v
            self.assertFalse(score(r)['released20'] or score(r)['strict'])

    def test_malformed(self):
        for r in (trace()[:-1], trace()+trace(), [trace()[0]], None):
            with self.assertRaises(ValueError):
                score(r)
        for col, v in ((0, True), (3, -1), (13, 1), (15, 4)):
            r = trace()
            r[-1][col] = v
            with self.assertRaises(ValueError):
                score(r)
        for gaps in ([90000, 80000], [59999, -90000], GAPS+[0]):
            with self.assertRaises(ValueError):
                task.score(trace(), gaps, 0)
        with self.assertRaises(ValueError):
            score(trace(), False)

    def test_pairs(self):
        self.assertEqual(len({k for i in range(32) for k in group(i)['keys']}), 128)
        for i, j in ((True, 0), (-1, 1), (32, 0), (0, 2), (0, False)):
            with self.assertRaises(ValueError):
                task.generate(i, j)

    def test_paired_screen(self):
        pic = dict(start=dict(reset='a'*64, end='b'*64, gaps_um=GAPS, sides_um=[140000,-140000], surface=True,
                             contact=False, initial_zone=False, angle_mdeg=0, shift_um=0), pixels=[12]*3,
                   mask='c'*64, rgb=dict(zip(VIEWS, ['1'*64,'2'*64])))
        other = deepcopy(pic)
        self.assertEqual(screen([pic,other]), [])
        other['rgb'][VIEWS[0]] = '4'*64
        self.assertEqual(screen([pic,other]), ['unequal_'+VIEWS[0]])
        other['start']['gaps_um'][1] += 1
        with self.assertRaises(ValueError):
            screen([pic,other])
        pic['pixels'][2] = 11
        self.assertEqual(screen([pic,deepcopy(pic)]), ['visibility'])


if __name__ == '__main__':
    unittest.main()
