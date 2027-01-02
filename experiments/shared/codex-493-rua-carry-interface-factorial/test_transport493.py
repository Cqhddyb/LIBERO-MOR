from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from transport493 import design, digest, adapter, base, MODES


class Wire(unittest.TestCase):
    def setUp(self):
        self.data = b''.join(struct.pack('<7f', x, .5, .2, .8, 0., -.0, -1.)
                             for x in [.8, 0., .003, .005, -.001, .5, -.5, 1.])

    def check(self,mode,received=None):
        return adapter.convert(self.data,mode,first=1,stop=7,width=2,received=received)

    def test_outside_and_other_channels(self):
        for mode in MODES:
            out,proof = self.check(mode)
            self.assertFalse(proof['receipt_verified'])
            self.assertTrue(self.check(mode,out)[1]['receipt_verified'])
            self.assertEqual(out[:28]+out[-28:],self.data[:28]+self.data[-28:])
            for i in range(0,len(out),28):
                self.assertEqual(out[i+8:i+28],self.data[i+8:i+28])

    def test_receipt_rejects_sign_flip(self):
        alt = bytearray(self.data)
        alt[23] ^= 128
        self.assertEqual(struct.unpack('<56f',alt),struct.unpack('<56f',self.data))
        with self.assertRaises(ValueError):
            self.check('native',bytes(alt))

    def test_rounding_and_canonical_zero(self):
        out,_ = self.check('q255')
        self.assertEqual(out[4*28:4*28+4],bytes(4))
        self.assertEqual(out[1*28+4:1*28+8],struct.pack('<f',64/127))
        self.assertEqual(out[6*28:6*28+4],struct.pack('<f',-64/127))

    def test_joint_order(self):
        q,_ = self.check('q255')
        wrong,_ = adapter.convert(q,'mean',first=1,stop=7,width=2)
        joint,_ = self.check('mean_q255')
        self.assertNotEqual(wrong,joint)
        self.assertEqual(joint[3*28:3*28+4],bytes(4))

    def test_sum(self):
        out,proof = self.check('mean')
        self.assertLess(proof['max_abs_block_sum_error'],1e-7)
        for i in (1,3,5):
            self.assertEqual(out[28*i:28*i+8],out[28*i+28:28*i+36])

    def test_incomplete_or_bad(self):
        for raw,step in [(self.data,4),(self.data[:-1],2),(self.data,True),
                         (self.data[:-4]+struct.pack('<f',float('inf')),2)]:
            with self.assertRaises(ValueError):
                adapter.convert(raw,'native',first=1,stop=7,width=step)

    def test_native(self):
        raw,proof = self.check('native',self.data)
        self.assertEqual(raw,self.data)
        self.assertIsNone(proof['first_change'])

    def test_plan(self):
        plan,_,_ = design()
        self.assertEqual(digest(plan),'a836df81af3ef08cb88f014a7b9bbd155a447266f5c88ceb131eea42c341cd52')
        self.assertEqual(len(set(base.keys(plan))),145)


if __name__ == '__main__':
    unittest.main()
