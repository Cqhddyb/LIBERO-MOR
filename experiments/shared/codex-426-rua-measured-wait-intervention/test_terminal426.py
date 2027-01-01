from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import terminal426 as t


def fixture():
    rows = [[0]*14+[7,1] for _ in range(280)]
    rows[0][12] = 4
    for r in rows:
        r[8]=-70000
    return rows


class Decomposition(unittest.TestCase):
    def test_tail(self):
        rows = fixture()
        rows[-21][12] = 4
        self.assertTrue(t.terminal(rows,90000,0)['strict'])
        rows[-20][12] = 4
        result = t.terminal(rows,90000,0)
        self.assertEqual(t.count([result])['patterns'],{'withdrawn':1})
        rows[-20][8] += 1
        self.assertEqual(t.count([t.terminal(rows,90000,0)])['patterns'],{'depth+along+withdrawn':1})

    def test_reference_drift_and_nominal(self):
        rows = fixture()
        rows[-1][0] = -1
        r = t.terminal(rows,90000,0)
        self.assertEqual((r['strict'],r['nominal'],r['final_gap_um']),(False,True,20001))
        self.assertEqual(t.count([r])['patterns'],{'depth':1})
        self.assertIsNone(t.count([]))


if __name__=='__main__':
    unittest.main()
