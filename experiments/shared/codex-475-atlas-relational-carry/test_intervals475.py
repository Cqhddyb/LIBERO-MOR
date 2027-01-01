"""Check two independent readers on one-tick and diagonal counterexamples."""
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit475 as audit
from test475 import trace, task, LINE


class Independent(unittest.TestCase):
    def match(self, data, line=LINE):
        for j in range(4):
            self.assertEqual(task.score(data, j, line), audit.judge(data, j, line))
        self.assertEqual(task.vertical_witness(data, line), audit.judge(data, 0, line, True))

    def test_roles(self):
        for k in (0, 1):
            for sign in (1, -1):
                for v in (True, False):
                    self.match(trace(k, sign, 21, v))

    def test_splice(self):
        for i in (10, 12, 13, 14, 22, 33, 34, 35, 40, 279):
            data = trace()
            data[i][12:14] = [0, 0]
            self.match(data)

    def test_corridor(self):
        for p in ([60000,55000], [60001,55000], [39000,52000], [0,0], [-9000,-12001]):
            data = trace()
            data[24][:2] = p
            self.match(data)

    def test_contacts(self):
        for i in range(4):
            data = trace()
            for row in data[27:27+i]:
                row[12] |= 4
            self.match(data)
        data[35][8] = 5001
        self.match(data)

    def test_recovery(self):
        data = trace()
        data[48:110] = data[:62]
        data[2:6] = data[10:14]
        data[276][17] -= 1
        self.match(data)


if __name__ == '__main__':
    unittest.main()
