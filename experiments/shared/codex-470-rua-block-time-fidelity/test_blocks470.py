from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run470 as r
from blocks470 import channel as c, np


class Temporal(unittest.TestCase):
    def setUp(self):
        self.x = np.linspace(-1., 1., 280*7).astype('<f4').reshape(280, 7)
        self.x[7,6] = -0.

    def test_final_prefix(self):
        y = c.transform(self.x,12,'direct')
        stats = c.verify(self.x,y,12,'direct')
        self.assertEqual((stats['last_width'],stats['selected_rows']), (4,136))
        want = self.x[-4:,:6].astype('float64').mean(0).astype('<f4')
        self.assertTrue(np.all(y[-4:,:6]==want))
        self.assertEqual(y[:12].tobytes(), self.x[:12].tobytes())
        self.assertEqual(stats['numeric']['first'],13)

    def test_exact_crossover(self):
        for width in (10,12):
            a,b,z = [c.transform(self.x,width,mode) for mode in r.b.MODES]
            for sl,writer,_ in c.segments(280,width,'both'):
                self.assertEqual(z[sl].tobytes(),(a if writer=='skill' else b)[sl].tobytes())
            for mode,y in zip(r.b.MODES,(a,b,z)):
                self.assertLessEqual(c.verify(self.x,y,width,mode)['max_mean_error'],2**-25)

    def test_native_signed_zero_and_missing_prefix(self):
        y = c.transform(self.x,10,'native')
        self.assertEqual(y.tobytes(),self.x.tobytes())
        y[7,6] = 0.
        self.assertRaises(ValueError,c.verify,self.x,y,10,'native')
        self.assertRaises(ValueError,c.verify,self.x,y[:-1],10,'native')

    def test_reject_wrong_writer_and_ulp(self):
        y = c.transform(self.x,12,'skill')
        self.assertRaises(ValueError,c.verify,self.x,y,12,'direct')
        self.assertRaises(ValueError,c.verify,self.x,y,10,'skill')
        y[0,1] = np.nextafter(y[0,1],np.float32(0))
        self.assertRaises(ValueError,c.verify,self.x,y,12,'skill')

    def test_invalid(self):
        for width in (True,0,21,12.5):
            self.assertRaises(ValueError,c.transform,self.x,width,'skill')
        self.assertRaises(ValueError,c.transform,self.x.astype('float64'),10,'skill')
        self.x[-1,5] = np.nan
        self.assertRaises(ValueError,c.transform,self.x,12,'direct')

    def test_static_keys_preserve_reset_replay(self):
        plan = r.read(r.b.HERE/'plan.json')
        self.assertEqual(r.digest(plan),r.PLAN)
        keys = r.all_keys(plan)
        self.assertEqual(len(set(keys)),46)
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            r.fresh([root],keys)
            (root/keys[-1]).mkdir()
            self.assertRaises(ValueError,r.fresh,[root],keys)

    def test_overlap(self):
        seen = {'a'}
        self.assertRaises(ValueError,r.b.unique,seen,'a')
        r.b.unique(seen,'b')
        self.assertRaises(ValueError,r.b.unique,seen,'b')

    def test_public_roles(self):
        plan = r.read(r.b.HERE/'plan.json')
        r.b.verify(plan)
        bad = deepcopy(plan)
        bad['entries'][0]['chunks'][0]['grip'] = '1'*64
        self.assertRaises(ValueError,r.b.verify,bad)


if __name__=='__main__':
    unittest.main()
