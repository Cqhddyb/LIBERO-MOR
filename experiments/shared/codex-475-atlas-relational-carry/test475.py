"""Fabricated sensor traces. Never imports the simulator or signs a physical ticket."""
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from carry475 import design, task

LINE = [150000, 200000]


def trace(obj=0, sign=1, count=20, vertical=False):
    def row(t, x=0, y=0, z=0, contact=False):
        a = [0]*12
        a[obj*4:obj*4+3] = [x, y, z]
        return a+[(1 << obj) if contact else 0, (3 << (obj*2)) if contact else 0,
                  7 ^ ((1 << obj) if z else 0), 7, 0, 0 if contact else 50000]
    result = [row(i) for i in range(280)]
    for i in range(10, 16+count):
        z = 70000 if 13 <= i <= 14+count else 0
        travel = sign if 14 <= i < 14+count and not vertical else 0
        result[i] = row(i, 48000*travel, 64000*travel, z, True)
    return result


def score(rows, j=0):
    return task.score(rows, j, LINE)


class Carry(unittest.TestCase):
    def test_reciprocal_axis(self):
        for role in range(4):
            data = trace(role//2, 1 if role in (0, 3) else -1)
            self.assertEqual([score(data,j)['strict'] for j in range(4)], [k == role for k in range(4)])
            self.assertTrue(task.score(data, role^1, [-150000, -200000])['strict'])
            self.assertEqual(score(data, role)['forward_um'], 80000)

    def test_no_terminal_shortcut(self):
        data = trace(vertical=True)
        self.assertTrue(task.vertical_witness(data, LINE)['strict'])
        self.assertTrue(score(data)['nominal20'])
        self.assertFalse(any(score(data,j)['tolerant'] for j in range(4)))
        idle = [data[-1]]*280
        self.assertFalse(task.vertical_witness(idle, LINE)['strict'])
        self.assertFalse(score(idle)['strict'])

    def test_dwell(self):
        self.assertFalse(score(trace(count=19))['tolerant'])
        self.assertEqual(score(trace())['grips'][0], dict(start=11, end=36, lifted=14, held=34, back=35, low=36))
        a = trace(count=25)
        a[21][0:2] = [0, 0]
        self.assertFalse(score(a)['strict'])

    def test_raise_before_departing(self):
        data = trace()
        data[13][2] = 52000
        self.assertFalse(score(data)['safe'])

    def test_must_return_high_before_descending(self):
        data = trace()
        data[34][2] = 54000
        self.assertFalse(score(data)['tolerant'])
        data[34][:3] = [48000,64000,50000]
        self.assertFalse(score(data)['safe'])

    def test_no_sliding_or_toss(self):
        data = trace()
        data[18][14] = 7
        self.assertFalse(score(data)['safe'])
        data[18][14], data[18][13] = 6, 1
        self.assertEqual(score(data)['first_high_loss'], 19)
        self.assertFalse(score(data)['tolerant'])

    def test_exact_corridor_limits(self):
        for pos, ok in [([39000,52000],True), ([38999,52000],False),
                        ([57000,76000],True), ([57001,76000],False),
                        ([60000,55000],True), ([60001,55000],False)]:
            data = trace()
            data[22][:2] = pos
            self.assertEqual(score(data)['strict'], ok)

    def test_brush_not_displacement(self):
        data = trace()
        data[16][12] |= 2
        self.assertFalse(score(data)['strict'])
        self.assertTrue(score(data)['tolerant'])
        data[16][4] = 5001
        self.assertFalse(score(data)['tolerant'])

    def test_regrasp(self):
        data = trace()
        for i in (1,2,3):
            data[i] = data[10].copy()
        self.assertTrue(score(data)['regrasp'])
        self.assertFalse(score(data)['strict'])
        self.assertTrue(score(data)['tolerant'])

    def test_lost_after_completion(self):
        data = trace()
        data[-1][-1] -= 1
        self.assertTrue(score(data)['lost_after_done'])
        self.assertFalse(score(data)['strict'])

    def test_bad_inputs(self):
        for line in (None, [0,0], [True,250000], [150000.,200000]):
            with self.assertRaises(ValueError):
                task.score(trace(), 0, line)
        with self.assertRaises(ValueError):
            score(trace()[:-1])
        with self.assertRaises(ValueError):
            score(trace(), True)
        data = trace()
        data[0][13] = 1
        with self.assertRaises(ValueError):
            score(data)

    def test_groups(self):
        self.assertEqual(len(design()['groups']), 16)
        with self.assertRaises(ValueError):
            task.generate(16, 0)


if __name__ == '__main__':
    unittest.main()
