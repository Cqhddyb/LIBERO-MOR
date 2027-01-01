"""Differential tests on artificial time series only. No simulation or policies."""
from pathlib import Path
import random
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test438 as synthetic
import audit438 as independent
from lift438 import task
from report438 import reasons


class TestIntervals(unittest.TestCase):
    def test_all_roles(self):
        rng = random.Random(438)
        for i in range(80):
            rows = synthetic.lift(i % 4)
            for _ in range(i % 7):
                k, v = rng.choice([(17, 0), (14, 0), (15, 0), (16, 1), (2, 45000), (6, 120000),
                                   (3, 90000), (13, 0), (12, 7), (9, -5001), (10, 4501)])
                rows[rng.randrange(280)][k] = v
            for j in range(4):
                x = task.score(rows, j)
                self.assertEqual(independent.judge(rows, j), x)
                self.assertEqual(not x['strict'], bool(reasons(x, j)))

    def test_multiple_returns(self):
        rows = synthetic.lift()
        rows[120:155] = rows[30:65]
        rows[-5][12] = 2
        observed = independent.judge(rows, 0)
        self.assertEqual(observed, task.score(rows, 0))
        self.assertTrue(observed['lost_after_done'])
        self.assertEqual(len(observed['grips']), 2)
        self.assertEqual(observed['first_done'], 85)
        self.assertFalse(observed['tolerant'])

    def test_short_runs(self):
        rows = synthetic.lift()
        for i in range(37, 58, 3):
            rows[i][13] = 1
        x = independent.judge(rows, 0)
        self.assertEqual(x, task.score(rows, 0))
        self.assertIsNone(x['first_hold'])
        self.assertEqual(x['longest_hover'], 0)
        self.assertIn('high_loss', reasons(x, 0))


if __name__ == '__main__':
    unittest.main()
