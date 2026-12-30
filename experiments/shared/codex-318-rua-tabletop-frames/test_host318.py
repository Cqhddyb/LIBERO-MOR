from pathlib import Path
import sys
import unittest
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import run318 as host


class TestHost(unittest.TestCase):
    def test_original(self):
        self.assertEqual(host.ROSTER,host.pin(host.inputs()[0]))
        self.assertEqual(host.control.plan.locked()[1],host.api.PLAN)
        self.assertFalse({'mujoco','libero','torch','robosuite'} & sys.modules.keys())

    def test_continuous_tape(self):
        u = np.zeros((560,7),dtype='<f4')
        t = dict(commands=host.sha(u.tobytes()))
        prefix = host.validate_tape(t,u)
        self.assertEqual(prefix,host.sha(u[:280].tobytes()))
        u[-1,1] = 1e-7
        with self.assertRaises(ValueError):
            host.validate_tape(t,u)

    def test_no_unsigned_underflow(self):
        x = np.zeros((256,256,3),dtype=np.uint8)
        x[0,0] = 255
        a,b = host.api.CAMERAS
        frames = [{a:x,b:255-x},{a:x,b:x},{a:255-x,b:x}]
        self.assertEqual(host.differences(frames),[[dict(changed=65536,abs_sum=765*65536)]*2,
            [dict(changed=65536,abs_sum=765*65536),dict(changed=0,abs_sum=0)]])
        with self.assertRaises(ValueError):
            host.colors({a:x,b:x.astype(np.float32)})


if __name__=='__main__':
    unittest.main()
