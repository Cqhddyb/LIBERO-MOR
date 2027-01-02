from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from recount497 import read, HERE, digest, verify, check, SEAL, REPORT


class Measured(unittest.TestCase):
    def setUp(self):
        self.src = read(HERE/'receipt.json')
        self.group = self.src['arms'][1]['instances']

    def test_actual_peers(self):
        self.assertEqual(digest(self.src),SEAL)
        report = verify(self.src)
        self.assertEqual(digest(report),REPORT)
        events = check(self.src,report)
        self.assertEqual([(i,t,peers) for s,i,j,t,peers in events if j==4],
                         [(i,t,[(0,4,0)]) for i in (1,2) for t in (87,88,89)])
        self.assertEqual(len(events),9)

    def test_query_substitution(self):
        self.group[1]['calls'][4]['packet'] = self.group[2]['calls'][4]['packet']
        with self.assertRaises(ValueError):
            verify(self.src)

    def test_wrong_epoch(self):
        self.group[0]['origin_ns'] += 50_000_000
        with self.assertRaises(ValueError):
            verify(self.src)

    def test_loss_of_return(self):
        self.group[0]['trace']['grants'].pop()
        with self.assertRaises(ValueError):
            verify(self.src)

    def test_hidden_in_summary(self):
        report = verify(self.src)
        report['arms'][1]['instances'][1]['deadlines'][-1][-1] = 'worker'
        with self.assertRaises(ValueError):
            check(self.src,report)


if __name__=='__main__':
    unittest.main()
