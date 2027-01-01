from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import delay426 as d


class Timing(unittest.TestCase):
    def test_ceil_and_cap(self):
        self.assertEqual([d.offset(x) for x in (1,d.STEP,d.STEP+1,120*d.STEP,400*d.STEP)],[1,1,2,120,120])
        for x in (0,-1,True,1.2):
            with self.assertRaises(ValueError):
                d.offset(x)

    def test_fixed_length_gripper_and_order(self):
        for grip in (-0.,0.3,-1.):
            data = [struct.pack('<7f',j/300,0,0,0,0,0,grip if j==159 else .98) for j in range(280)]
            blank = struct.pack('<7f',0,0,0,0,0,0,grip)
            for delta in (1,2,19,20,79,119,120):
                want = b''.join(data[:160]+[blank]*delta+data[160:-delta])
                self.assertEqual(d.shift(b''.join(data),delta),want)

    def test_no_change_rejected(self):
        for data,n in ((b'\0'*7840,50),(b'\0'*7840,121),(b'\0'*7839,1),(b'\xff'*7840,1)):
            with self.assertRaises(ValueError):
                d.shift(data,n)

    def test_duplicate_despite_other_identity(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            ref = dict(k=dict(job=dict(bddl=d.sha(b'x'))))
            job = dict(key='a'*64,source='k',commands=d.sha(b'y'))
            d.fresh(root,ref,[job])
            old = root/('b'*64)
            old.mkdir()
            (old/'input.bddl').write_bytes(b'x')
            (old/'applied.bin').write_bytes(b'y')
            with self.assertRaises(ValueError):
                d.fresh(root,ref,[job])


if __name__=='__main__':
    unittest.main()
