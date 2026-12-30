from pathlib import Path
import sys
import unittest
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import host325 as h


class Transport(unittest.TestCase):
    def test_active(self):
        u = np.linspace(-1,1,840*7,dtype='<f4').reshape(840,7)
        u[280] = [-1.,-.5,-0.,.5,1.,.125,-.51]
        ref = u.tobytes()
        for m in h.study.MODES:
            for c in h.study.ORDER:
                a,sent = h.project(u,m,c,0)
                self.assertEqual(u.tobytes(),ref)
                self.assertEqual(sent[:280].tobytes(),u[:280].tobytes())
                self.assertEqual(sent[:,-1].tobytes(),u[:,-1].tobytes())
                self.assertEqual([d['changed_ticks'] for d in a['error']],[280*int(v) for v in c])
                for flag,d in zip(c,a['error']):
                    h.audit.residual(d,127 if m=='q127' else 7,flag=='1')
                if c[0]=='1' and m=='q7':
                    self.assertEqual(float(sent[280,1]),float(np.float32(-4/7)))
                    self.assertFalse(np.signbit(sent[280,2]))

    def test_idle(self):
        a = np.tile(h.old.crossed.WAIT,(840,1))
        for m in h.study.MODES:
            for c in h.study.ORDER:
                doc,sent = h.project(a,m,c,0)
                self.assertEqual(a.tobytes(),sent.tobytes())
                self.assertFalse(any(d['changed_ticks'] for d in doc['error']))
        a[300,2] = -0.0
        doc,sent = h.project(a,'q7','10',0)
        self.assertNotEqual(a.tobytes(),sent.tobytes())
        self.assertEqual(doc['error'][0]['changed_ticks'],0)

    def test_reject(self):
        a = np.zeros((840,7),dtype='<f4')
        for value in (a[:500],a[:,:6],a.astype(np.float64),a+np.float32(2),a+np.float32(np.nan)):
            with self.assertRaises(ValueError):
                h.study.transmit(value,'q7','11')
        self.assertFalse({'torch','libero','mujoco','robosuite'}&sys.modules.keys())


if __name__=='__main__':
    unittest.main()
