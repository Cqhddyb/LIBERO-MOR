from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read410 as a
from read410 import task


def trace(role=0,starts=(),length=3):
    rows = [[0]*12+[0,0,7,7,0,50000] for i in range(280)]
    for t in starts:
        for i in range(t,t+length):
            rows[i][12:14] = [1<<role,1<<(role*2)]
    return rows


class Contact(unittest.TestCase):
    def test_passive_terminal(self):
        r = task.score(trace(),0)
        self.assertTrue(r['nominal20'] and r['withdrawn20'] and r['safe'])
        self.assertFalse(r['strict'])

    def test_4x4_identity(self):
        for m in range(4):
            frames = trace(m//2,(96,190) if m%2 else (96,))
            self.assertEqual([task.score(frames,j)['strict'] for j in range(4)],[j==m for j in range(4)])

    def test_dwell_and_gap_boundary(self):
        self.assertFalse(task.score(trace(0,[81],2),0)['strict'])
        self.assertTrue(task.score(trace(0,[81,104]),1)['strict'])
        self.assertFalse(task.score(trace(0,[81,103]),1)['strict'])
        self.assertTrue(task.score(trace(0,[81,103]),0)['strict'])
        rows = trace(0,[81,104])
        rows[105][13] = 0
        self.assertFalse(task.score(rows,1)['strict'])

    def test_reject_instantaneous_disturbance(self):
        for col,num in [(0,5001),(3,5001),(12,4),(16,1),(14,3)]:
            rows = trace(0,[81])
            rows[72][col] = num
            self.assertFalse(task.score(rows,0)['strict'])
        r = trace(0,[88])
        r[-20][17] -= 1
        self.assertFalse(task.score(r,0)['strict'])
        r[-20][17] += 1
        r[-21][17] -= 1
        self.assertTrue(task.score(r,0)['strict'])

    def test_bad_stream(self):
        for item in (trace()[:-1],trace()+trace(),trace()[:-1]+[[False]*18]):
            with self.assertRaises(ValueError):
                task.score(item,1)
        r = trace()
        r[0][13] = 3
        with self.assertRaises(ValueError):
            task.score(r,0)

    def test_roles(self):
        self.assertEqual(len(a.plan()['groups']),16)
        for index,role in ((True,0),(-1,1),(1,4),(2,False)):
            with self.assertRaises(ValueError):
                task.generate(index,role)


if __name__=='__main__':
    unittest.main()
