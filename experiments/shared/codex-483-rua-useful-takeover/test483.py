"""Offline controls only. Include timestamp boundaries, missed slots and signed zero."""
from copy import deepcopy
from pathlib import Path
from struct import pack
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan483 as plan
from plan483 import base, budget, read, digest


def tape(patch):
    return b''.join(pack('<7f', i/512 if patch and 146 <= i < 154 else -0., 0., 0., 0., 0., 0., (-1.)**i)
                    for i in range(280))


class TestBinding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = read(plan.HERE/'plan.json')
        cls.a, _, cls.b = plan.original()

    def test_roster(self):
        plan.verify(self.p, self.a, self.b)
        self.assertEqual(len(set(base.keys(self.p))), 289)
        self.assertEqual(digest(self.p), '767372ceac05da9e0ecaa4f7860d36aab089ae0fb0a4f0aa02477a141e551c47')

    def test_wrong_slot(self):
        for field, value in [('first', 146), ('lag', True), ('changed', [147]), ('receipt_checked', True)]:
            p = deepcopy(self.p)
            p['jobs'][0]['proof'][field] = value
            with self.assertRaises(ValueError):
                plan.verify(p, self.a, self.b)

    def test_cannot_rename_an_old_result(self):
        p = deepcopy(self.p)
        j = p['jobs'][0]
        j['proof']['delivered'] = self.a['jobs'][3]['proof']['delivered']
        j['key'] = digest([j['start'], j['proof']['delivered']])
        with self.assertRaises(ValueError):
            plan.verify(p, self.a, self.b)


class TestWindow(unittest.TestCase):
    def test_rounding(self):
        for ns, delay in ((0,0), (1,1), (50_000_000,1), (50_000_001,2), (200_000_000,4), (350_000_000,7),
                          (350_000_001,8), (600_000_000,12)):
            raw, proof = budget.deliver(tape(False), tape(True), ns)
            self.assertEqual(proof['lag'], delay)
            self.assertEqual(proof['changed'], list(range(146+delay, 154)))
            self.assertEqual(proof['first'], 146+delay if delay < 8 else None)
            self.assertEqual(proof['remaining'], max(8-delay, 0))
            self.assertFalse(proof['receipt_checked'])
            if delay >= 8:
                self.assertEqual(raw, tape(False))

    def test_use_absolute_position(self):
        left, right = tape(False), tape(True)
        for lag in range(9):
            wait = lag*budget.PERIOD
            got, proof = budget.deliver(left, right, wait)
            for i in range(280):
                z = slice(28*i, 28*i+28)
                self.assertEqual(got[z], (right if 146+lag <= i < 154 else left)[z])
            self.assertEqual(budget.deliver(left, right, wait, received=got)[1], dict(proof, receipt_checked=True))

    def test_reject_late_shift_and_signed_zero(self):
        left, right = tape(False), tape(True)
        wrong = left[:153*28]+right[146*28:147*28]+left[154*28:]
        with self.assertRaises(ValueError):
            budget.deliver(left, right, 350_000_000, received=wrong)
        with self.assertRaises(ValueError):
            budget.deliver(left, right, 350_000_000, received=bytes(4)+left[4:153*28]+right[153*28:])

    def test_no_other_changes(self):
        for slot in (0, 147*28+12, 149*28+24, 154*28):
            wrong = tape(True)[:slot]+pack('<f', 0.5)+tape(True)[slot+4:]
            with self.assertRaises(ValueError):
                budget.deliver(tape(False), wrong, 1)

    def test_invalid(self):
        for bad in (True, 0.0, -1, None):
            with self.assertRaises(ValueError):
                budget.deliver(tape(False), tape(True), bad)
        for bad in (tape(False), tape(True)[:-1], pack('<f', float('nan'))+tape(True)[4:]):
            with self.assertRaises(ValueError):
                budget.deliver(tape(False), bad, 0)


if __name__ == '__main__':
    unittest.main()
