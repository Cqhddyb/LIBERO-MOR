import unittest

from report import decode


TOUCH = 2 | (1 << 15)
HELD = TOUCH | 4
LIFT = HELD | 8
FREE = 32 | 64


def row(*prefix, stable=False):
    tail = 280 - len(prefix) if stable else 0
    return dict(complete=True, horizon=280, observed_steps=280, cell='original_A',
                first_grasp='A', grasp_t=3, t_old=None, t_new=281-tail if stable else None,
                source_done=281-tail if stable else None, tail=tail, stable=stable,
                runs=[[1, k] for k in prefix] + [[280-len(prefix), FREE if stable else 0]])


class TestReport(unittest.TestCase):
    def test_regrasp(self):
        r = decode(row(TOUCH, TOUCH, LIFT, 0, 0, 0, TOUCH, TOUCH, HELD, stable=True))
        self.assertTrue(r['contact_loss'] and r['regrasp'] and r['regrasp_stable'])
        self.assertTrue(r['stable_without_carry'])

    def test_short_gap_and_stable(self):
        r = decode(row(TOUCH, TOUCH, LIFT, 0, 0, stable=True))
        self.assertFalse(r['contact_loss'] or r['regrasp'])

    def test_wrong_target(self):
        r = row(TOUCH, TOUCH, LIFT, stable=True)
        r.update(cell='swapped_B', stable=False, tail=0, t_old=r['t_new'], t_new=None)
        m = decode(r)
        self.assertTrue(m['first_wrong'] and m['alternative_hold'] and m['fail_no_touch'])
        self.assertTrue(m['done_unstable'])

    def test_held_no_lift(self):
        r = decode(row(TOUCH, TOUCH, HELD))
        self.assertTrue(r['fail_hold_no_lift'])
        self.assertFalse(r['contact_loss'])

    def test_step_and_forward_are_separate(self):
        r = row(TOUCH, TOUCH, LIFT, stable=True)
        r['source_done'] += 1
        m = decode(r)
        self.assertTrue(m['done_time_mismatch'] and m['done_late_one'] and m['stable'])

    def test_corrupt(self):
        for key, value in [('runs', [[279, 0]]), ('runs', [[280, 65536]]),
                           ('grasp_t', 4), ('tail', 99), ('source_done', 281)]:
            r = row(TOUCH, TOUCH, LIFT)
            r[key] = value
            with self.subTest(key=key), self.assertRaises(AssertionError):
                decode(r)


if __name__ == '__main__':
    unittest.main()
