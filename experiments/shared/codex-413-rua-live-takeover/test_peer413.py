"""Synthetic upper/lower timing fixture, using only sentinel images and artificial motor blocks."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import time
import unittest

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import live413 as a
import vla_diag_pair_runtime as rt
from vla_diag_rua_open_control import observe


class Handback(unittest.TestCase):
    def test_live_upper_with_synthetic_reply(self):
        instruction = a.h.pairs.reference.generate(52,0)[0]['instruction']
        with TemporaryDirectory() as d, ThreadPoolExecutor(max_workers=1) as pool:
            root = Path(d)
            for key in ('upper.py','direct.py'):
                (root/key).write_bytes(a.FILES[key].read_bytes())
            np.zeros((4,2,64,64,3),dtype='<i4').tofile(root/'visual.bin')
            motor = np.zeros((2,2,280,7),dtype='<f4')
            motor[:,:,:,0] = np.arange(280)/512
            motor.tofile(root/'motor.bin')
            spool = root/'spool'
            spool.mkdir()
            for run,response in enumerate((b'K',b'R')):
                with rt.peer(root/'upper.py',a.source(root/'upper.py'),20) as ask:
                    for t in range(0,280,20):
                        obs = dict(agentview_image=np.full((256,256,3),10+run,np.uint8),
                                   robot0_eye_in_hand_image=np.full((256,256,3),27,np.uint8),
                                   robot0_eef_pos=np.array([t*.001,0.,.3]),robot0_eef_quat=np.array([0.,0.,0.,1.]),
                                   robot0_gripper_qpos=np.zeros(2))
                        data = rt.wire(observe(instruction,obs))
                        if t==120:
                            before = data
                        ticket = pool.submit(ask,data,rt.clock()+10_000_000_000)
                        if t==160:
                            box = spool/a.sha(data)
                            end = time.monotonic()+4
                            while not (box/'ready').exists() and time.monotonic()<end:
                                time.sleep(.005)
                            self.assertEqual((box/'input').read_bytes(),before+data)
                            (box/'reply').write_bytes(sha256(before+data).digest()+response)
                            (box/'sent').touch()
                        block,ns = ticket.result(timeout=12)
                        if t<(200 if run==0 else 160):
                            self.assertIsNone(block)
                        else:
                            k = t if run==0 else t-40
                            self.assertEqual(block.tobytes(),motor[0,0,k:k+20].tobytes())
                    self.assertTrue((box/'received').exists())
                    self.assertEqual(len(list(spool.iterdir())),run+1)


if __name__=='__main__':
    unittest.main()
