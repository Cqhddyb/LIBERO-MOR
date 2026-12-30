from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import read297 as r


def plain():
    z = '0'*280
    return dict(fingers=[z]*5,contacts=[z]*5,goal=[z]*2,motion=[z]*2,within=[True]*5)


class TestRead(unittest.TestCase):
    def test_early_streak_and_loss(self):
        v = plain()
        v['goal'][1] = '1'*10+'0'*260+'1'*10
        s = r.recount(v,1)
        self.assertTrue(s['strict'])
        self.assertIs(s['strict20'],False)
        v['goal'][1] = '0'*270+'1'*10
        self.assertIsNone(r.recount(v,1)['strict20'])

    def test_cross_grips(self):
        v = plain()
        v['fingers'][0] = '3'*3+'0'*277
        v['contacts'][0] = '1'*3+'0'*277
        v['motion'][0] = '2'*2+'0'*278
        self.assertTrue(r.recount(v,0)['first_correct'])
        self.assertIsNone(r.recount(v,0)['carry'])
        self.assertTrue(r.recount(v,1)['other_run3'])
        v['fingers'][4],v['contacts'][4] = v['fingers'][0],v['contacts'][0]
        self.assertFalse(r.recount(v,0)['first_correct'])

    def test_brush(self):
        v = plain()
        v['goal'][0] = '1'*280
        v['contacts'][4] = '11'+'0'*278
        self.assertTrue(r.recount(v,0)['tolerant'])
        v['within'][4] = False
        self.assertFalse(r.recount(v,0)['tolerant'])
        self.assertTrue(r.recount(v,0)['strict'])

    def test_missing_samples(self):
        for k in ('goal','motion','contacts','fingers'):
            v = plain()
            v[k][0] = v[k][0][:-1]
            with self.assertRaises(ValueError):
                r.recount(v,0)
        v = plain()
        v['fingers'][4] = '1'*280
        with self.assertRaises(ValueError):
            r.recount(v,1)

    def test_order(self):
        self.assertEqual(r.order('pilot',r.FIT)+r.order('train_rest',r.FIT),r.order('train',r.FIT))
        with self.assertRaises(ValueError):
            r.order('pilot','00'*32)


if __name__=='__main__':
    unittest.main()
