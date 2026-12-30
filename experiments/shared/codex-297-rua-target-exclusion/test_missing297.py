from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import missing297 as m
from test_capture297 import fake


class Missing(unittest.TestCase):
    def test_rejects_held_fixed(self):
        jobs,rows = m.original()
        rows.extend(fake(j) for j in jobs[17:])
        self.assertEqual(m.sheet(rows)['accepted'],47)
        obj = m.pair(jobs[-1])[1]
        rows[-1]['hits'][obj] = 11
        self.assertEqual(m.sheet(rows)['rejected'],2)
        rows[-1]['hits'][obj] = 12
        self.assertEqual(m.sheet(rows)['rejected'],1)
        rows[5]['hits']['butter'] = 12
        with self.assertRaises(ValueError):
            m.sheet(rows)

    def test_reuse(self):
        jobs,prior = m.original()
        rows = prior+[fake(j) for j in jobs[17:]]
        for bad in (rows[:47],rows[:17]+list(reversed(rows[17:]))):
            with self.assertRaises(ValueError):
                m.sheet(bad)
        rows[-1]['end'] = rows[0]['end']
        with self.assertRaises(ValueError):
            m.sheet(rows)


if __name__=='__main__':
    unittest.main()
