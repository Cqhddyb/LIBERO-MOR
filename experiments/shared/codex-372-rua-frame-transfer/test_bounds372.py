"""Identification bounds are ranges over shared completions, not independent arm imputations."""
import csv
from itertools import product
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import bounds372 as b


class Bounds(unittest.TestCase):
    def test_sharp_effect(self):
        for bits in product((False,True),repeat=7):
            c,d,m,n,a,e,f = bits
            values = [[c,d],[m,n],[a,None],[e,f]]
            x = b.endpoints(values)
            delta = (e+f)-(m+n)-a+c+d
            self.assertEqual(x['contrasts']['interaction'],dict(numerators=[delta-1,delta],denominator=2))
            self.assertEqual(x['counts']['attenuated'],[int(a),a+1])
            self.assertEqual(x['both_roles']['attenuated'],[0,int(a)])
            self.assertEqual(x['contrasts']['both']['lost'],[int(c and not e)+int(d and not f)]*2)
            self.assertEqual(x['contrasts']['attenuation_observed']['n'],[2,2])

    def test_bad_panels(self):
        for v in ([[False]]*4,[[False,True]]*3,[[False,0]]*4,[[False,None]]*4,[[True,False]]*3+[[True]]):
            self.assertRaises(ValueError,b.endpoints,v)
        self.assertRaises(ValueError,b.range_of,[1,30],[1,29])

    def test_blanks_not_zero(self):
        rows = [dict(index=81,status='verified',values=dict(strict=False,touched=True)),
                dict(index=81,status='replay_initialization_failed',values=None)]
        good,bad = list(csv.DictReader(b.table(rows).decode('ascii').splitlines()))
        self.assertEqual([good['strict'],bad['strict'],bad['touched']],['False','',''])

    def test_no_counterfeit_replay(self):
        result = b.a.read(b.u.STOP)
        self.assertRaises(ValueError,b.merge,b.a.lock(),result)


if __name__=='__main__':
    unittest.main()
