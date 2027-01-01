"""Synthetic IPC with fake observations and a fixed answer. No physics or 8B calls."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
import unittest
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import release443 as a
import bridge443 as b
from test443 import fake
import vla_diag_pair_runtime as rt


class TestPeer(unittest.TestCase):
    def test_ipc(self):
        for i,j,end in ((0,3,150),(7,0,210)):
            with self.subTest(end=end), TemporaryDirectory() as d, ThreadPoolExecutor(max_workers=1) as pool:
                parts = [np.full((280,7),n/4.,dtype='<f4').tobytes() for n in range(4)]
                for mode in a.MODES:
                    path = Path(d)/mode
                    actor = dict(upper=a.sha(a.adapter(i,end,mode)), skill=a.sha(a.adapter(i,end,'skill')),
                                 config=a.sha(b''.join(parts)))
                    b.stage(path,i,end,mode,dict(actor=actor),parts)
                    with rt.peer(path/'upper.py',actor['upper'],10) as up, rt.peer(path/'skill.py',actor['skill'],10) as low:
                        out = []
                        for t in range(0,280,10):
                            data = fake(i,j,t//10)
                            cut = rt.clock()+10**10
                            ticket = pool.submit(up,data,cut)
                            if t == end:
                                box = path/'spool'/str(j)
                                while not (box/'ready').exists() and rt.clock()<cut:
                                    time.sleep(.005)
                                blob = (box/'input').read_bytes()
                                self.assertEqual(blob,fake(i,j,10)+data)
                                b.unpack(blob,i,j)
                                (box/'reply').write_bytes(b.response(blob,False,i,j))
                                (box/'sent').touch()
                            block,_ = ticket.result(timeout=12)
                            if t < end:
                                self.assertIsNone(block)
                                block,_ = low(data,cut)
                            out.append(block.tobytes())
                        self.assertTrue((box/'received').exists())
                        self.assertEqual(b''.join(out),a.override(parts[j],end,(not a.ask_high(i,j)) == (mode=='live')))


if __name__ == '__main__':
    unittest.main()
