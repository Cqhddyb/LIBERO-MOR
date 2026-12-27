from copy import deepcopy
import unittest

import numpy as np

import exam142 as ex
from exam142 import residual, transport


class PrecisionTests(unittest.TestCase):
    def test_identity_and_boundary(self):
        x = np.array([0.,-0.,1.,-1.,.5,-.5,-1.],dtype=np.float32)
        out = transport(x,'f32')
        self.assertEqual(out.tobytes(),x.tobytes())
        self.assertFalse(np.shares_memory(out,x))
        for mode,n in [('q127',127),('q7',7)]:
            z = transport(x,mode)
            self.assertEqual(z.tolist()[:4],[0,0,1,-1])
            self.assertAlmostEqual(z[4],((n+1)//2)/n)
            self.assertAlmostEqual(z[5],-z[4])

    def test_no_grip_conversion_or_precision_drift(self):
        src = np.random.default_rng(142).uniform(-1,1,(280,7)).astype(np.float32)
        src[0,6] = -0.
        for mode,n in [('q127',127),('q7',7)]:
            mapped = transport(src,mode)
            self.assertEqual(mapped[:,6].tobytes(),src[:,6].tobytes())
            self.assertEqual(transport(mapped,mode).tobytes(),mapped.tobytes())
            stats = residual(src,mapped,mode)
            self.assertLessEqual(stats['max_abs'],.5/n+1e-7)
            self.assertEqual(stats['changed_ticks'],280)
            mapped[0,6] = 0.
            self.assertRaises(ValueError,residual,src,mapped,mode)

    def test_invalid_input_not_clipped(self):
        for src in (np.zeros(7),np.zeros((2,6),'f'),np.zeros((0,7),'f'),np.full(7,1.2,'f'),
                    np.full(7,np.nan,'f'),np.zeros((1,2,7),'f')):
            self.assertRaises(ValueError,transport,src,'q7')
        self.assertRaises(ValueError,transport,np.zeros(7,'f'),'q6')

    def test_event_and_receipt_guards(self):
        rows = []
        for i in range(4):
            p = ex.original(i)
            job = ex.b.reference()[0][i]
            rows.append(dict(label=ex.label(i,'f32'),grants=ex.expected_grants(job['suffix']=='RETRY'),
                 servo=p['requested'],physical=p,replay=ex.sha(ex.encode(p)),
                 residual=residual(np.zeros((280,7),'f'),np.zeros((280,7),'f'),'f32')))
        ex.check_group(0,'f32',rows)
        self.assertRaises(ValueError,ex.check_group,0,'q127',rows)
        self.assertRaises(ValueError,ex.check_group,0,'f32',rows[::-1])
        bad = deepcopy(rows)
        bad[2]['grants'][0]['returned'] = False
        self.assertRaises(ValueError,ex.check_group,0,'f32',bad)
        bad = deepcopy(rows)
        bad[0]['physical']['states'] = 'wrong'
        bad[0]['replay'] = ex.sha(ex.encode(bad[0]['physical']))
        self.assertRaises(ValueError,ex.check_group,0,'f32',bad)

    def test_residual_not_vs_an_old_trajectory(self):
        x = np.zeros((5,7),'f')
        x[3,2] = 0.03
        z = transport(x,'q7')
        v = residual(x,z,'q7')
        self.assertEqual([v[k] for k in ('first','changed_ticks','changed_values')],[4,1,1])
        x[1,1] = 1.
        self.assertRaises(ValueError,residual,x,z,'q7')


if __name__=='__main__':
    unittest.main()
