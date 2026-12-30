"""CPU-only contract tests; none of these assertions establish real proprioception NC."""
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace as Box
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import transport302 as t
from transport302 import p


class Tools:
    @staticmethod
    def resize_with_pad(x,h,w):
        if not x.flags.c_contiguous or (h,w) != (224,224):
            raise AssertionError('not rotated and packed')
        return x[:h,:w]


class TestInterface(unittest.TestCase):
    def setUp(self):
        self.clean = {k:v for k,v in t.frame(1,'direct').items() if k in ('instruction',p.FRONT,p.WRIST)}

    def test_only_two_views(self):
        out = p.observation(self.clean,Tools)
        self.assertEqual(out['prompt'],t.TEXT)
        self.assertEqual(out['observation/image'][0,0].tolist(),[21,1,3])
        self.assertEqual(out['observation/wrist_image'][0,0].tolist(),[31,1,4])
        self.assertEqual(out['observation/state'].tobytes(),bytes(32))
        for key in self.clean:
            with self.assertRaises(ValueError):
                p.observation({k:v for k,v in self.clean.items() if k != key},Tools)
        for k,v in [('instruction',' '),('instruction',3),('id','foo'),('robot0_eef_pos',[1,2,3]),
                    (p.FRONT,np.zeros((256,256,3))), (p.WRIST,np.zeros((3,256,256),np.uint8))]:
            with self.assertRaises(ValueError):
                p.observation(dict(self.clean,**{k:v}),Tools)

    def test_native_tail_checked_even_when_discarded(self):
        for raw in (np.zeros((5,7)),np.zeros((1,10,7)),np.zeros((10,8)),np.ones((10,7),int)):
            with self.assertRaises(ValueError):
                p.commands(dict(actions=raw))
        for x in [float('nan'),float('inf'),1e200]:
            raw = np.ones((10,7))
            raw[-1,-1] = x
            with self.assertRaises(ValueError):
                p.commands(dict(actions=raw))

    def test_action_sign_and_ownership(self):
        raw = np.full((10,7),-1.25,np.float32)
        raw[:5,6] = [-0.,.125,.5,1.,-.125]
        reply = p.commands(dict(actions=raw))
        self.assertEqual(reply.shape,(5,7))
        self.assertEqual(reply[:,6].tobytes(),raw[:5,6].tobytes())
        self.assertTrue(np.all(reply[:,:6] == -1))
        self.assertFalse(np.shares_memory(raw,reply))
        self.assertTrue((raw[:,:6] == -1.25).all())

    def test_no_silent_state_path(self):
        cfg = Box(name='pi05_libero',model=Box(action_horizon=10,pi05=True,discrete_state_input=False),
                  data=Box(extra_delta_transform=False,repo_id='physical-intelligence/libero'))
        model = Box(_rng=0,_model=Box(pi05=True),_is_pytorch_model=False)
        p.contract(cfg,model)
        for obj,k,v in ((cfg.model,'action_horizon',5),(cfg.model,'pi05',False),
                        (cfg.model,'discrete_state_input',True),(cfg.data,'extra_delta_transform',True),
                        (model,'_is_pytorch_model',True),(model._model,'state_proj',1)):
            with patch.object(obj,k,v,create=True),self.assertRaises(ValueError):
                p.contract(cfg,model)

    def test_fresh_rng(self):
        def infer(_):
            model._rng += 1
            return dict(actions=np.full((10,7),(model._rng-p.SEED)/10))
        model = Box(infer=infer)
        with patch.object(p,'load',return_value=(model,Tools,int)):
            policy = p.Policy()
        with self.assertRaises(ValueError):
            policy.predict(self.clean)
        policy.reset()
        first = policy.predict(self.clean).tobytes()
        self.assertNotEqual(first,policy.predict(self.clean).tobytes())
        policy.reset()
        self.assertEqual(first,policy.predict(self.clean).tobytes())

    def test_offline_and_scoped(self):
        with tempfile.TemporaryDirectory() as path:
            root = Path(path)/'checkpoint'
            stub = Box(maybe_download=None)
            cfg = Box(assets_dirs=Path(path)/'unused')
            with p.local_only(stub,cfg,root,Path('tok')):
                self.assertEqual(stub.maybe_download(str(root)),root)
                self.assertEqual(stub.maybe_download('gs://big_vision/paligemma_tokenizer.model'),Path('tok'))
                with self.assertRaises(ValueError):
                    stub.maybe_download(str(root),force_download=True)
                with self.assertRaises(ValueError):
                    stub.maybe_download('other')
            self.assertIsNone(stub.maybe_download)

    def test_real_worker_synthetic_backend(self):
        self.assertEqual(p.digest(t.run()),'3bd0d81d16e149fe461525f0e5795ae80533e1ca82659f67aa1ff1becf63e2f9')


if __name__ == '__main__':
    unittest.main()
