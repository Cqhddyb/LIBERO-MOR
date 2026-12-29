"""Dry checks on generated packets. No simulator or model is imported."""
from collections import deque
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import pilot257 as p
import checks257 as mock
from pilot257 import cam, worker, np
from vla_diag import contract


class Local:
    def __init__(self):
        self.spec = contract(cam.INTERFACE)
        self.queue = deque()
        self.count = 0

    def reset(self):
        self.queue.clear()

    def predict(self,obs):
        self.count += 1
        return np.full((p.H,7), self.count/100, np.float32),0.1


class Checks(unittest.TestCase):
    def setUp(self):
        self.client = Local()
        self.obs = cam.sample()
        self.obs['agentview_image'] = np.arange(256*256*3,dtype=np.uint8).reshape(256,256,3)
        self.obs['robot0_eye_in_hand_image'] = self.obs['agentview_image'][:,::-1].copy()
        self.assertFalse(np.array_equal(self.obs['agentview_image'],self.obs['robot0_eye_in_hand_image']))
        self.record = dict(expected=dict(rgb={name:cam.view_hash(self.obs[name+'_image'])
                                               for name in p.gate.CAMERAS}),
                           task=dict(instruction=self.obs['instruction']))
        self.wrap = p.Transport(self.client,self.record)

    def test_no_privileged_or_mislabeled_view(self):
        self.wrap.reset()
        for fields in (dict(id=1), dict(instruction='x'), dict(agentview_image=self.obs['robot0_eye_in_hand_image'])):
            with self.assertRaises(ValueError):
                self.wrap.predict({**self.obs,**fields})
        self.assertEqual(self.client.count,0)

    def test_trim(self):
        self.wrap.reset()
        with self.assertRaises(ValueError):
            self.wrap.reset()
        a,_ = self.wrap.predict(self.obs)
        with self.assertRaises(ValueError):
            self.wrap.verify(a)

    def test_action_replay(self):
        self.wrap.reset()
        tape = np.vstack([self.wrap.predict(self.obs)[0] for _ in range(56)])
        proof = self.wrap.verify(tape)
        self.assertEqual(len(proof['packets']),56)
        tape[-1,-1] = .9
        with self.assertRaises(ValueError):
            self.wrap.verify(tape)
        with self.assertRaises(ValueError):
            self.wrap.predict(self.obs)
        self.assertEqual(self.client.count,56)

    def test_missing_authorization(self):
        with tempfile.TemporaryDirectory() as d:
            grant,root = Path(d)/'release.json',Path(d)/'target'
            pin = p.pin(worker.SYNTHETIC)
            with self.assertRaises(ValueError):
                worker.release(grant,worker.SYNTHETIC,pin,root)
            p.write(grant,worker.SYNTHETIC)
            with self.assertRaises(ValueError):
                worker.release(grant,cam.RESERVATION,pin,root)
            worker.release(grant,worker.SYNTHETIC,pin,root)
            root.mkdir()
            with self.assertRaises(ValueError):
                worker.release(grant,worker.SYNTHETIC,pin,root)

    def test_separate_profile(self):
        expected = p.pin(worker.SYNTHETIC)
        self.assertEqual(expected,'ece14ae053c7965414fcd0157058ce29112095d6ce0d8f2dbfe27baca022bf27')
        proof = dict(reservation=expected,profile=cam.synthetic(mock.MockWorker(),lambda:None))
        self.assertEqual(worker.validate(proof)['real_calls'],0)
        for k in ('device','runtime','interpreter','launcher','reset_seed','files'):
            bad = dict(worker.SYNTHETIC)
            bad[k] = 'changed'
            with self.assertRaises(ValueError):
                worker.validate(dict(proof,reservation=p.pin(bad)))
        with self.assertRaises(ValueError):
            worker.validate(dict(proof,reservation=p.pin(cam.RESERVATION)))

    def test_wrong_launcher_or_stale_worker(self):
        with tempfile.TemporaryDirectory() as d:
            runner = Path(d)/'entry'
            runner.write_bytes(b'#!/bin/sh\nexec python3 "$@"\n')
            with self.assertRaises(ValueError):
                worker.check_launcher(runner)
        earlier = '54571a3a634c1a5d77c6634bd004a06e5aac19aba772c4fa19afa5359cc98186'
        with self.assertRaises(ValueError):
            worker.validate(dict(reservation=earlier,profile=cam.synthetic(mock.MockWorker(),lambda:None)))

    def test_no_overshoot(self):
        for i in (True, -1, 2, 9, 12):
            with self.assertRaises(ValueError):
                p.job({},i)
        with self.assertRaises(ValueError):
            p.paired({},[])

    def test_hardware(self):
        with patch.dict(p.os.environ,ATLAS_POLICY_DEVICE='unit'),patch.object(cam,'visible'), \
                patch.object(worker.subprocess,'check_output') as fn:
            fn.return_value = ', '.join(('unit',*worker.MACHINE))
            worker.device(1,'unit')
            for value in ('other, '+', '.join(worker.MACHINE), 'unit, wrong, driver'):
                fn.return_value = value
                with self.assertRaises(ValueError):
                    worker.device(1,'unit')

    def test_not_loaded(self):
        self.assertTrue({'libero','robosuite','mujoco','torch'}.isdisjoint(sys.modules))


if __name__ == '__main__':
    unittest.main()
