import unittest
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_reply_margin as m


class Timers(unittest.TestCase):
    def row(self, *clocks):
        return dict(zip((*m.TIMERS,'policy_wait_ns','wall_ns'),clocks))

    def test_equal(self):
        t = 69*m.PERIOD
        for j,expected in enumerate((*m.LAYERS,'fits')):
            times = [t]*j + [t+1]*(5-j)
            r = m.budget(self.row(*times),280,210,1)
            self.assertEqual(r['first_miss'],expected)
            self.assertEqual(sum(r['nonoverlap_ns'].values()),t+1)

    def test_exclusive(self):
        report = m.summarize([self.row(1,2,3,4,5),self.row(5,6,7,8,9)],280,210)
        self.assertEqual(report['control_wall_ns'],14)
        self.assertEqual(report['all_policy_wait_ns'],12)
        self.assertEqual(report['sim_ns'],28000000000)
        self.assertEqual(sum(report['nonoverlap_ns'].values()),14)
        self.assertEqual(report['first_miss']['1']['fits'],2)
        self.assertIsNone(report['online_score'])

    def test_reject(self):
        for x in ((2,1,3,4,5),(1,2,3,4),(1,2,3,4,False),(0,2,3,4,5)):
            with self.assertRaises(ValueError):
                m.budget(self.row(*x),280,210,1)
        for window in (0,-1,False,71):
            with self.assertRaises(ValueError):
                m.budget(self.row(1,2,3,4,5),280,210,window)
        with self.assertRaises(ValueError):
            m.summarize([self.row(1,2,3,4,5)],280,210,[1,1])


if __name__=='__main__':
    unittest.main()
