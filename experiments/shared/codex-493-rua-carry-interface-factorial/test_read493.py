from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from read493 import comparison,ORDER,EVENTS,summarize
from audit493 import independent


def example_rows(patterns):
    rows = []
    for idx,p in enumerate(patterns):
        r = dict(start=idx//4,role=idx%4)
        for arm,bit in zip(ORDER,p,strict=True):
            r[arm] = {k:bit=='1' for k in EVENTS}
            r[arm].update(forward_um=10,cross_um=12,dwell=24,outside_ticks=0,high_loss_ticks=0)
        rows.append(r)
    return rows


class TestRecount(unittest.TestCase):
    def test_joint_only(self):
        data = example_rows(['1110','0001','1010','0110'])
        result = summarize(data)
        independent(data,result)
        v = result['events']['strict']
        self.assertEqual((v['joint_only'],v['joint_only_gain'],v['joint_only_loss']),(2,1,1))

    def test_cancelling(self):
        data = example_rows(['1010','0101'])
        result = summarize(data)
        independent(data,result)
        self.assertEqual(result['events']['strict']['arms']['q255'],dict(count=1,gains=1,losses=1))

    def test_bad_pair(self):
        data = example_rows(['1111','1111'])
        with self.assertRaises(ValueError):
            summarize([data[0],data[0]])
        data[0]['mean']['strict'] = 1
        with self.assertRaises(ValueError):
            comparison(data,'strict')

    def test_tamper(self):
        data = example_rows(['0001','1110'])
        result = summarize(data)
        result['events']['strict']['patterns'] = {'0010':1,'1101':1}
        with self.assertRaises(ValueError):
            independent(data,result)


if __name__ == '__main__':
    unittest.main()
