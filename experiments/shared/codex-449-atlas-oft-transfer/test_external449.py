import hashlib
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from transport449 import core, code, ext, inputs, Stub


class TestExternal(unittest.TestCase):
    def test_locations(self):
        with patch.dict(os.environ,{'OFT449_SOURCE':'.'}):
            self.assertRaises(ValueError,ext.local,'OFT449_SOURCE')
        with patch.dict(os.environ,{'TRANSFORMERS_OFFLINE':'0'}):
            self.assertRaises(ValueError,ext.before_load)
        self.assertFalse(set(('prismatic','transformers','torch','libero','robosuite','mujoco')) & set(sys.modules))

    def test_scope(self):
        d = code.pinned()
        self.assertEqual([d[k]['count'] for k in (code.OFT,code.TRANSFORMERS)],[85,1669])
        self.assertEqual([len(d[k]['observed']) for k in (code.OFT,code.TRANSFORMERS)],[10,1])
        self.assertEqual(ext.INTERFACE['horizon'],8)
        self.assertTrue(ext.INTERFACE['wrist'] and ext.INTERFACE['uses_proprio'] and ext.INTERFACE['uses_language'])

    def test_source_binding(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp).resolve()
            data = b'abc'
            rec = {'x.py':[3,hashlib.sha1(b'blob 3\0'+data).hexdigest()]}
            info = dict(count=1,manifest=code.pin(rec),observed={'x.py':code.sha(data)})
            self.assertRaises(ValueError,code.checkout,p,info)
            (p/'x.py').write_bytes(data)
            code.checkout(p,info)
            self.assertRaises(ValueError,code.checkout,p,dict(info,manifest='0'*64))
            (p/'x.py').write_bytes(b'abd')
            self.assertRaises(ValueError,code.checkout,p,info)
            (p/'x.py').write_bytes(data)
            (p/'old.pyc').write_bytes(b'')
            self.assertRaises(ValueError,code.checkout,p,info)

    def test_no_hidden_policy_state(self):
        worker = Stub()
        self.assertRaises(ValueError,worker.predict,inputs(0))
        worker.reset()
        first = worker.predict(inputs(0))
        worker.backend._actions.append(None)
        self.assertRaises(ValueError,worker.predict,inputs(1))
        worker.reset()
        self.assertEqual(first.tobytes(),worker.predict(inputs(0)).tobytes())
        self.assertEqual(first[:,6].tolist(),[1.,-1.]*4)

    def test_wrong_inputs_stop(self):
        for change in ({'task_id':4},{'suite':'any'},{'role':'direct'},
                       {'robot0_eye_in_hand_image':np.zeros((256,256,3),np.uint8)},
                       {'agentview_image':np.zeros((256,256,3),np.uint8)}):
            w = Stub()
            w.reset()
            self.assertRaises(ValueError,w.predict,dict(inputs(0),**change))
            self.assertFalse(w.ready)

    def test_refuses_norm_fallback_and_wrong_horizon(self):
        for key,value in [('unnorm_key','libero_10_no_noops'),('num_open_loop_steps',7),('use_diffusion',True)]:
            w = Stub()
            setattr(w.backend.cfg,key,value)
            self.assertRaises(ValueError,w.reset)


if __name__=='__main__':
    unittest.main()
