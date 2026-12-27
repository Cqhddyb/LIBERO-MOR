from collections import Counter,defaultdict
import unittest

import protocol152 as p
import train152


class Rotation(unittest.TestCase):
    def test_reconstruct(self):
        for h in range(3):
            self.assertEqual(p.spec(h),p.build(h))
            self.assertEqual(len(p.expected_views(h,p.gate_batch(h))),8)
            self.assertEqual(len(p.expected_views(h,p.positions(h))),80)
            self.assertNotIn(p.DEV[h].replace('_',' '), ' '.join(x['instruction'] for x in p.spec(h)['samples']))

    def test_matched_positions(self):
        common = {}
        for h in range(3):
            keys = p.pool.selected(h)
            stream = p.positions(h)
            self.assertEqual(len(stream),4800)
            offsets = defaultdict(set)
            for n,(i,t) in enumerate(stream):
                self.assertEqual(common.setdefault(n,t),t)
                offsets[i].add(t)
            self.assertTrue(all(0 in v and len(v)==60 and max(v)<235 for v in offsets.values()))
            for n in range(0,4800,8):
                counts = Counter((p.corpus.target_id(keys[i]),keys[i][2]) for i,t in stream[n:n+8])
                self.assertEqual(counts,{(target,x):2 for target in range(3) if target!=h for x in p.LAYOUTS})

    def test_fit_and_schedule(self):
        for h in range(3):
            fit = p.controls(h)
            self.assertEqual(len(fit),8)
            self.assertTrue(all(v in p.positions(h) for v in fit))
            self.assertRaises(ValueError,p.verify_gate,{},h)
        self.assertAlmostEqual(p.rate(30),2e-6)
        self.assertAlmostEqual(p.rate(300),2e-7)
        self.assertRaises(ValueError,p.rate,0)
        self.assertRaises(ValueError,p.rate,301)


if __name__=='__main__':
    unittest.main()
