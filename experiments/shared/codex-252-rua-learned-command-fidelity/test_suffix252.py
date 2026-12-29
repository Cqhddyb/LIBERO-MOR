"""Pure numeric probes, plus a read-only admission check. No simulator imports for the probes."""
from pathlib import Path
import sys
import unittest

import numpy as np
sys.path[:0] = [str(Path(__file__).resolve().parent),str(Path(__file__).resolve().parents[3]/'scripts')]
import vla_diag_rua_suffix_codec as c


class Suffix(unittest.TestCase):
    def setUp(self):
        self.t = np.zeros((280,7),dtype='<f4')
        self.t[:,6] = np.linspace(-1.,1.,280)
        self.t[119:123,:6] = [0.5,-0.5,1.,-1.,0.1,-0.1]

    def test_precision_and_boundary(self):
        for mode, bound, half in [('q127',127,64),('q7',7,4)]:
            x = c.transform(self.t,mode)
            self.assertEqual(x[:120].tobytes(),self.t[:120].tobytes())
            self.assertEqual(x[:,6].tobytes(),self.t[:,6].tobytes())
            self.assertEqual(x[120,0],np.float32(half/bound))
            self.assertEqual(x[120,1],-np.float32(half/bound))
            wire = c.verify(self.t,x,mode)
            self.assertEqual((wire['first_wire'],wire['first'],wire['changed_ticks']),(121,121,3))
            self.assertLessEqual(wire['max_abs'],.5/bound+1e-7)

    def test_independent_rounding(self):
        rng = np.random.default_rng(252)
        x = rng.uniform(-1.,1.,(280,7)).astype('<f4')
        result = c.proof(x,['a']*280,0,'tbd')
        self.assertEqual(len({result[k] for k in ('original','q7','q127')}),3)
        for mode in c.LEVELS:
            self.assertEqual(result[mode],c.sha(c.transform(x,mode).tobytes()))

    def test_signed_zero(self):
        self.t.fill(0)
        self.t[120,1] = -0.0
        x = c.transform(self.t,'q7')
        report = c.verify(self.t,x,'q7')
        self.assertEqual(report['signed_zero'],1)
        self.assertIsNone(report['first'])
        self.assertEqual(report['first_wire'],121)
        x[120,1] = -0.0
        with self.assertRaises(ValueError):
            c.verify(self.t,x,'q7')

    def test_mutations(self):
        for i,j in [(110,0),(120,6),(184,3)]:
            x = c.transform(self.t,'q127')
            x[i,j] += .0002
            with self.assertRaises(ValueError):
                c.verify(self.t,x,'q127')
        for t in (self.t.astype('<f8'),self.t[:-1],self.t[:,:6],self.t*2, self.t*np.nan):
            with self.assertRaises(ValueError):
                c.transform(t,'q7')

    def test_numeric_and_state_changes_are_distinct(self):
        base = ['a']*280
        new = list(base)
        new[127] = 'b'
        self.assertEqual(c.divergence(base,new,121),dict(first_state=128,different_states=1,different_end=False))
        self.assertIsNone(c.divergence(base,base,121)['first_state'])
        for t in (None,130,120):
            with self.assertRaises(ValueError):
                c.divergence(base,new,t)

    def test_frozen_pairs(self):
        import plan252 as p
        doc, key = p.locked()
        self.assertEqual(key,'a62e0c0935c58987cfe63a0346d4e545fa19f2495dd9fe60d93d1b3333b1abb4')
        self.assertEqual({x['slot'] for g in doc['groups'] for x in g['rows']},set(range(136))-set(doc['excluded']))
        self.assertEqual([x['slot'] for x in doc['groups'][0]['rows']],[0,1])


if __name__ == '__main__':
    unittest.main()
