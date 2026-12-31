"""Offline checks only. No simulator, training arrays or retained controls."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import fit372 as f
from fit372 import fault as p


class TestProbe(unittest.TestCase):
    def test_readout_not_origin(self):
        for mode in p.MODES:
            self.assertEqual(p.observe(mode,0),None if mode in ('combined','missing_x') else 0)
        for bad in [False,None,3000000,-3000000,0.0,float('nan')]:
            self.assertRaises(ValueError,p.observe,'combined',bad)

    def test_boundaries_and_other_channels(self):
        u = struct.pack('<7f',-0.75,-0.,1.,-0.125,0.,0.5,-1.)
        v = struct.pack('<f',-0.375)+u[4:]
        for mode in p.MODES:
            damp = mode in ('attenuated','combined')
            tape = u*90+(v if damp else u)*100+u*90
            self.assertEqual(f.write_tape(u*280,mode),tape)
            self.assertEqual(p.check(mode,u*280,tape),list(range(90,190)) if damp else [])
        for zero in (-0.,0.):
            command = struct.pack('<f',zero)+u[4:]
            self.assertEqual(p.apply('combined',189,command),command)

    def test_corrupt_writes(self):
        u = struct.pack('<7f',1.,0,0,0,0,0,1.)
        for t in (-1,True,280,1.0):
            self.assertRaises(ValueError,p.apply,'missing_x',t,u)
        for bad in (u[4:], u+b'0', bytearray(u), *(u[:24]+struct.pack('<f',v) for v in
                   (float('nan'),float('inf'),-1.001))):
            self.assertRaises(ValueError,p.apply,'calibrated',1,bad)
        for bad in (u*279,u*281,u*280,u*90+(u[:-4]+struct.pack('<f',-1.))+u*189):
            self.assertRaises(ValueError,p.check,'attenuated',u*280,bad)
        self.assertRaises(ValueError,p.check,'unknown',u*280,u*280)

    def test_train_groups_and_phase_partition(self):
        spec = f.check_scope()
        groups = spec['groups']
        self.assertEqual(len(groups),16)
        self.assertEqual(sorted((i,j) for g in groups for i,j,_ in g),[(i,j) for i in f.TRAIN for j in (0,1)])
        self.assertEqual(sorted(f.PHASES['pilot']+f.PHASES['tail']),[8,9,*range(11,16),*range(80,88)])
        self.assertEqual(f.PHASES['pilot'],(8,80))
        for i in (*f.TEST,10,24,48):
            self.assertRaisesRegex(ValueError,'372 training',f.train,None,i,0,None)

    def test_route(self):
        for x,y in [(100,500),(-500,100)]:
            a,b = f.centres([x]*16+[y]*16)
            self.assertEqual([f.route(z,[a,b]) for z in [x,y,(x+y)//2,None]],[0,1,0,2])
        for bad in ([1]*32,[1]*15+[3]+[2]*16,[1]*31,[1]*16+[True]*16):
            self.assertRaises(ValueError,f.centres,bad)
        self.assertRaises(ValueError,f.route,True,[1,2])

    def test_bank_layout(self):
        bank = b''.join(bytes([i])*f.SPAN for i in range(48))
        for slot in range(16):
            for branch in range(3):
                self.assertEqual(f.select(bank,slot,branch),bytes([slot*3+branch])*f.SPAN)
        for x,y in [(-1,0),(16,0),(False,1),(0,-1),(0,3)]:
            self.assertRaises(ValueError,f.select,bank,x,y)
        self.assertRaises(ValueError,f.select,bank[1:],0,0)


if __name__=='__main__':
    unittest.main()
