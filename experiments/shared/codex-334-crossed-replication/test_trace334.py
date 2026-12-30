"""Check the trace reader with synthetic contacts and repeated surfaces, not additional trials."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from trace334 import classify, units


class RetryTrace(unittest.TestCase):
    def test_highest_evidence(self):
        seq = '033333'+'0'*274
        self.assertEqual(classify([None]*3,'1230'*70),'no_confirmed_grasp')
        self.assertEqual(classify([4,None,None],seq),'grasp_only')
        self.assertEqual(classify([4,5,None],seq),'lift_only')
        self.assertEqual(classify([4,5,6],seq),'carry')

    def test_not_bilateral(self):
        with self.assertRaises(ValueError):
            classify([3,None,None],'1'*280)
        with self.assertRaises(ValueError):
            classify([3,5,6],'333030'+'0'*274)

    def test_bad_order_and_short_segment(self):
        for bad in ([3,None,7],[3,9,8],[4,4,4],[3,9,281]):
            with self.assertRaises(ValueError):
                classify(bad,'3'*280)
        with self.assertRaises(ValueError):
            classify([None]*3,'0'*279)

    def test_count_shared_rows_only_once(self):
        rows = [dict(ids=[i,i+1],reset=i) for i in (2,4,6)]
        stats,keys = units(rows,[('a',0,1),('a',0,2),('a',1,2)])
        self.assertEqual(stats,dict(rectangles=3,object_pairs=1,distinct_rows=3,resets=3,positions=6,max_reuse=2))
        self.assertEqual(len(keys),6)
        self.assertEqual(units(rows,[])[0]['positions'],0)


if __name__=='__main__':
    unittest.main()
