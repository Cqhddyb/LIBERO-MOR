"""Synthetic traces only. Do not instantiate the simulator here."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parent))
from lift438 import group, task


def quiet():
    return [0]*12+[0, 0, 7, 7, 0, 60000]


def lift(role=0):
    obj = role//2
    rows = [quiet() for _ in range(280)]
    for i in range(30, 65):
        row = rows[i]
        row[12:14] = [1 << obj, 3 << (2*obj)]
        if 38 <= i < 58:
            row[obj*4+2] = (1+role%2)*60000
            row[14] -= 1 << obj
    return rows


class Tests(unittest.TestCase):
    def test_cross(self):
        for i in range(16):
            self.assertEqual(4, len(set(group(i)['requests'])))
        for j in range(4):
            for k in range(4):
                a = task.score(lift(j), k)
                self.assertEqual(a['strict'], j == k)
                self.assertEqual(a['tolerant'], j == k)

    def test_idle(self):
        a = task.score([quiet() for _ in range(280)], 3)
        self.assertTrue(a['nominal20'])
        self.assertFalse(a['tolerant'])

    def test_dwell(self):
        for index, value in ((2, 44000), (2, 75001), (14, 7)):
            rows = lift()
            rows[51][index] = value
            self.assertFalse(task.score(rows, 0)['tolerant'])
        rows = lift()
        rows[38][2] = 45000
        rows[57][2] = 75000
        self.assertTrue(task.score(rows, 0)['strict'])

    def test_regrasp(self):
        rows = lift()
        rows[33] = quiet()
        a = task.score(rows, 0)
        self.assertTrue(a['regrasp'] and a['tolerant'] and not a['strict'])
        rows[33][2] = 10001
        self.assertFalse(task.score(rows, 0)['tolerant'])

    def test_air_loss(self):
        rows = lift()
        rows[34][2] = 30000
        rows[34][13] = 2
        a = task.score(rows, 0)
        self.assertEqual(a['first_high_loss'], 35)
        self.assertTrue(a['first_hold'] and a['final20'] and not a['tolerant'])

    def test_same_grasp(self):
        rows = lift()
        for i in range(58, 61):
            rows[i] = quiet()
        a = task.score(rows, 0)
        self.assertTrue(a['first_hold'] and a['regrasp'])
        self.assertFalse(a['first_lowered'] or a['tolerant'])

    def test_bystander(self):
        for n in (1, 2, 3):
            rows = lift()
            for i in range(n):
                rows[i][12] = 2
                rows[i][4] = 5000
            a = task.score(rows, 0)
            self.assertFalse(a['strict'])
            self.assertEqual(a['tolerant'], n <= 2)
        for idx, v in ((4, 5001), (11, 5001), (0, 20001), (3, 20001), (16, 1), (14, 5), (2, 75001)):
            rows = lift()
            rows[0][idx] = v
            self.assertFalse(task.score(rows, 0)['tolerant'])

    def test_withdrawal(self):
        for idx, v in ((0, 15001), (3, 15001), (17, 49999), (12, 1), (14, 6)):
            rows = lift()
            rows[-20][idx] = v
            a = task.score(rows, 0)
            self.assertTrue(a['lost_after_done'] and not a['tolerant'])
            rows[-20] = quiet()
            rows[-21][idx] = v
            self.assertTrue(task.score(rows, 0)['strict'])

    def test_invalid(self):
        for k, v in ((13, 1), (0, True), (15, 9), (17, 0.5), (8, 10000001)):
            rows = lift()
            rows[0][k] = v
            with self.assertRaises(ValueError):
                task.score(rows, 0)
        with self.assertRaises(ValueError):
            task.score(lift()[:-1], 0)
        with self.assertRaises(ValueError):
            task.generate(True, 1)


if __name__ == '__main__':
    unittest.main()
