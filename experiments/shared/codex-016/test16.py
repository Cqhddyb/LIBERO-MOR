"""Synthetic checks for the container exception and feedback comparisons."""
import unittest
from score16 import classify, count_pair, first_run, motion


def score(tail):
    trace = [8]*235
    codes = ['0']*235
    for i, k in enumerate(tail, 235-len(tail)):
        codes[i] = str(k)
        trace[i] |= (4 if k else 0) + (k & 1)
    return classify(bytes(trace), ''.join(codes), 10)


class Scores(unittest.TestCase):
    def test_basket_only(self):
        s = score([2]*10)
        self.assertEqual((s['strict'],s['relaxed'],s['relaxed_only']), (0,1,1))
        self.assertEqual(s['basket_last10'], 10)

    def test_target_or_other_even_once(self):
        for bad in (1,3,4,5,6,7):
            for i in range(10):
                s = score([2]*i + [bad] + [0]*(9-i))
                self.assertEqual((s['strict'],s['relaxed']), (0,0))

    def test_earlier_contact_allowed(self):
        s = score([7]+[0]*10)
        self.assertEqual((s['strict'],s['relaxed'],s['other_steps']), (1,1,1))

    def test_ever_and_now(self):
        s = classify([8]*225+[0]+[8]*9, '0'*235, 8)
        self.assertEqual((s['relaxed_first'],s['outside_later'],s['relaxed']), (10,1,0))

    def test_no_early_count(self):
        s = classify([8]*17 + [0]*218, '0'*235, 8)
        self.assertEqual((s['relaxed_first'],s['outside_later']), ('',''))

    def test_exhaustive_terminal_contact_types(self):
        for code in range(8):
            s = score([code])
            self.assertEqual((s['strict'],s['relaxed']), (int(not code),int(code in (0,2))))

    def test_invalid_mask(self):
        for bad in ('0'*234, '1'*235, '8'*235, '2'*235):
            with self.assertRaises(AssertionError):
                classify([8]*235, bad, 10)

    def test_gain_direction(self):
        p = count_pair([(1,1),(1,0),(1,0),(0,1)])
        self.assertEqual((p['B_only'],p['C_only'],p['net_pp']), (2,1,25))

    def test_reset_on_gap(self):
        self.assertEqual(first_run([True]*9+[False]+[True]*10),20)


if __name__ == '__main__':
    unittest.main()
