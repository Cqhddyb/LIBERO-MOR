from copy import deepcopy
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from read391 import path, plan, FAULTS, PHASES


class TestProbe(unittest.TestCase):
    def test_schedule(self):
        groups = plan()['groups']
        self.assertEqual(set(groups), set(PHASES))
        self.assertEqual(len({r['key'] for jobs in groups.values() for r in jobs}), 20)
        self.assertEqual({group[i]['arm'] for group in groups.values() for i in (1,6)}, set(FAULTS)-{'native-servo'})

    def test_wire(self):
        u = struct.pack('<7f', 1.,-.2,.125,.75,.25,-0.,-0.)
        v = bytes(24)+u[24:]
        for t in path.RETURNS:
            a = u*560
            b = u*t+v*20+u*(540-t)
            w = path.transport(a,b,a,t)
            self.assertEqual(w['changed'],list(range(t,t+20)))
            for bad in (a, b[:-1], b[:28*t]+bytes(28)+b[28*(t+1):], b[:28*t]+b[28*t+1:]+b'0'):
                with self.assertRaises(ValueError):
                    path.transport(a,bad,a,t)
        for t in (141,40,140.,True):
            with self.assertRaises(ValueError):
                path.check_fault(t)

    def test_bad_grant(self):
        m = dict(fault=140, ticks=560, physical_ns=100,wall_ns=110,photos=['c'*64]*18, camera_ns=30,
                 reads=36,captures=18,hits=18,receipts=path.pin([path.receipt(t) for t in range(560)]),
                 grants=path.promised(),retired=[140,420])
        path.audit(m,140)
        for key, v in [('retired',[140]),('captures',19),('ticks',559),('camera_ns',120),('wall_ns',True),
                       ('grants',m['grants'][:1]),('receipts','b'*64),('photos',m['photos'][1:])]:
            with self.assertRaises(ValueError):
                path.audit(dict(m,**{key:v}),140)
        wrong = deepcopy(m)
        wrong['grants'][1]['remaining'] = 0
        with self.assertRaises(ValueError):
            path.audit(wrong,140)


@unittest.skipIf(sys.flags.no_site,'NumPy runtime only')
class Synthetic(unittest.TestCase):
    def setUp(self):
        import numpy as np
        import vla_diag_rua_fixture as f
        self.tape = f.synthetic()
        self.initial = dict(zip(f.INPUTS[2:],(np.zeros(3),np.array([0.,0.,0.,1.]),np.zeros(2))))
        self.sink = []
        self.calls = []

    def step(self,u):
        self.sink.append(u)
        return self.initial

    def photo(self,camera):
        import numpy as np
        self.calls.append((len(self.sink),camera))
        return np.full((256,256,3),len(self.calls),np.uint8)

    def test_transport(self):
        import numpy as np
        for fault in (None,140,420):
            self.sink.clear()
            self.calls.clear()
            a,b,m = path.execute('synthetic',self.initial,iter(self.tape),self.step,self.photo,fault)
            self.assertEqual(a.tobytes(),self.tape.tobytes())
            self.assertEqual(b.tobytes(),np.stack(self.sink).tobytes())
            self.assertEqual(self.calls,[(t,c) for t in path.PHOTOS for c in path.VIEWS])
            w = path.transport(a.tobytes(),b.tobytes(),self.tape.tobytes(),fault)
            self.assertEqual(len(w['changed']),0 if fault is None else 20)
            self.assertEqual(m['grants'],path.promised())

    def test_no_deadline_reset(self):
        with self.assertRaisesRegex(ValueError,'deadline'):
            path.execute('clock',self.initial,iter(self.tape),self.step,self.photo,140,
                         clock=lambda:len(self.sink)*500000000)
        self.assertEqual(len(self.sink),480)


if __name__ == '__main__':
    unittest.main()
