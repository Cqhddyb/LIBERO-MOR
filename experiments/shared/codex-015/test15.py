"""Synthetic threshold, pairing and temporal tests. Python 3.10+, assertions enabled."""
import unittest

from events15 import ANY, IN, NEAR, HIGH, STEPS, encode, timeline
from score15 import count_pair
from terminal15 import inspect_window
from contacts15 import classify


class Events(unittest.TestCase):
    def test_released_before_replan(self):
        s = timeline([0]*8 + [3|ANY|HIGH]*3 + [0]*(STEPS-11),8)['end']
        self.assertEqual(s['first']['regrasp'],3)
        self.assertEqual(s['first']['relift'],3)
        self.assertFalse(s['now']['held'])

    def test_unbroken_hold_is_not_regrasp(self):
        end = timeline([3|ANY|HIGH]*STEPS,10)['end']
        self.assertEqual(end['first']['held'],3)
        self.assertNotIn('regrasp', end['first'])

    def test_two_step_gap(self):
        trace = [3|ANY]*STEPS
        trace[10:12] = [0]*2
        self.assertNotIn('regrasp', timeline(trace,10)['end']['first'])

    def test_missing_one_step_of_contact(self):
        trace = [0]*STEPS
        trace[10:15] = [3|ANY,3|ANY,1|ANY,3|ANY,3|ANY]
        end = timeline(trace,10)['end']
        self.assertIn('touch',end['first'])
        self.assertNotIn('held',end['first'])

    def test_high_after_release_is_not_lift(self):
        trace = [0]*STEPS
        trace[8:12] = [3|ANY]*3 + [HIGH]
        end = timeline(trace,8)['end']
        self.assertIn('regrasp',end['first'])
        self.assertNotIn('relift',end['first'])

    def test_terminal_contact_cancels_placement(self):
        trace = [IN]*STEPS
        trace[-1] |= ANY
        end = timeline(trace,8)['end']
        self.assertEqual(end['first']['placed'],10)
        self.assertFalse(end['now']['placed'])

    def test_exact_terminal_boundary(self):
        for k in (9,10):
            end = timeline([0]*(STEPS-k) + [IN]*k,10)['end']
            self.assertEqual(end['now']['placed'],k == 10)

    def test_snapshot_time(self):
        trace = [0]*STEPS
        trace[50] = NEAR
        s = timeline(trace,10)
        self.assertEqual(s[40]['first'],{})
        self.assertEqual(s[100]['first']['near'],41)
        self.assertFalse(s[100]['now']['near'])

    def test_invalid_trace(self):
        with self.assertRaises(AssertionError):
            timeline([0]*(STEPS-1),8)
        with self.assertRaises(AssertionError):
            encode(1,False,False,True,False)
        with self.assertRaises(AssertionError):
            timeline([3]*STEPS,8)

    def test_paired(self):
        s = count_pair([(1,1),(1,0),(1,0),(0,1),(0,0)])
        self.assertEqual(s['net_pp'],20)
        self.assertEqual((s['B_only'],s['C_only']),(2,1))


class Terminal(unittest.TestCase):
    def test_contact_type_partition(self):
        trace = [IN]*STEPS
        trace[-10] |= ANY
        self.assertEqual(inspect_window(trace, 8), (10, False, True, 'inside_other_only', False))
        trace[-1] |= ANY | 2
        self.assertEqual(inspect_window(trace, 8), (10, False, True, 'inside_target', False))

    def test_transient_outside_after_placement(self):
        trace = [IN]*STEPS
        trace[20] = 0  # H + 11, immediately after the first qualifying window.
        trace[-2] |= ANY
        self.assertEqual(inspect_window(trace, 10), (10, False, True, 'inside_other_only', True))

    def test_outside_before_first_is_excluded(self):
        trace = [0]*(STEPS-11) + [IN]*10 + [IN | ANY]
        self.assertEqual(inspect_window(trace, 8), (226, False, True, 'inside_other_only', False))

    def test_partial_terminal_window(self):
        trace = [IN]*STEPS
        trace[-10] = 0
        self.assertEqual(inspect_window(trace, 8), (10, False, True, 'not_always_inside_clear', True))
        trace[-10] = IN
        self.assertEqual(inspect_window(trace, 8), (10, True, False, 'inside_clear', False))

    def test_no_placement(self):
        self.assertEqual(inspect_window([0]*STEPS, 8),
                         (None, False, False, 'not_always_inside_clear', False))


class ContactIdentities(unittest.TestCase):
    def test_mixed_contact_window(self):
        masks = [{}]*7 + [{'food_1': 2}, {'basket_1': 1}, {'milk_1': 3}]
        trace = [0]*(STEPS-3) + [ANY | 2, ANY, ANY]
        self.assertEqual(classify('food_1', masks, trace), 'target_basket_other')
        self.assertEqual(classify('food_1', [{}]*10, [0]*STEPS), 'none')

    def test_contacts_must_match_events(self):
        trace = [0]*(STEPS-1) + [ANY | 2]
        for last in ({}, {'food_1': 1}, {'basket_1': 2}):
            with self.assertRaises(AssertionError):
                classify('food_1', [{}]*9+[last], trace)


if __name__ == '__main__':
    unittest.main()
