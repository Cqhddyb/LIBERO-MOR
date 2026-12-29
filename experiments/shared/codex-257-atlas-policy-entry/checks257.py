"""Numpy-only dry run. Neither the simulator nor the actual policy can be started here."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import camera257 as c
from vla_diag import contract
from vla_diag_atlas_session import policy_worker  # import boundary only
from camera257 import np


class MockWorker:
    def __init__(self):
        self.info = dict(interface=c.INTERFACE, file_sha256=c.ADAPTER_HASH)
        self.spec = contract(c.INTERFACE)
        self.n = 0
        self.changed = False

    def reset(self):
        self.n += 1

    def predict(self, obs):
        assert set(obs) == {'robot0_eef_pos','robot0_eef_quat','robot0_gripper_qpos','instruction',
                            'agentview_image','robot0_eye_in_hand_image'}
        cmd = np.zeros((10,7),np.float32)
        if self.changed and self.n == 2:
            cmd[0,0] = -0.
        return cmd, 2.0


class TestSafety(unittest.TestCase):
    def test_code(self):
        self.assertEqual(c.digest(c.encode(c.RESERVATION)),
                         '861d36cc757d56bd04d7b13a98711084211c06e75be12d975b5322eae703b136')
        self.assertTrue({'libero','mujoco','robosuite','torch'}.isdisjoint(sys.modules))

    def test_needs_grant(self):
        with tempfile.TemporaryDirectory() as name, patch.object(c, 'HERE', Path(name)):
            root = Path(name)/'new'
            pin = c.digest(c.encode(c.RESERVATION))
            with self.assertRaises(ValueError):
                c.authorize(root,pin)
            c.write(Path(name)/'camera-release.json',c.RESERVATION)
            with self.assertRaises(ValueError):
                c.authorize(root,'0'*64)
            c.authorize(root,pin)
            root.mkdir()
            with self.assertRaises(ValueError):
                c.authorize(root,pin)

    def test_profile(self):
        client = MockWorker()
        guards = []
        doc = c.synthetic(client,lambda: guards.append(client.n))
        self.assertEqual(guards,[1,2])
        self.assertEqual(doc['inputs'],['0e0459f4e90299f652676bc3f7e0021998f85d2a9140b82298d593557ababf13']*2)
        self.assertEqual(c.check_profile(doc),c.digest(c.encode(doc)))
        for k,v in [('blocks',[]),('inputs',['1'*64]*2),('worker',{}),('task_id',2)]:
            with self.assertRaises(ValueError):
                c.check_profile({**doc,k:v})

    def test_signed_zero(self):
        client = MockWorker()
        client.changed = True
        with self.assertRaisesRegex(ValueError,'first block'):
            c.synthetic(client,lambda: None)

    def test_wrong_implementation(self):
        client = MockWorker()
        client.info['file_sha256'] = '0'*64
        with self.assertRaises(ValueError):
            c.synthetic(client,lambda: None)
        self.assertEqual(client.n,0)

    def test_owners(self):
        with patch.object(c.subprocess,'check_output',return_value=b'101\n'):
            c.visible(0,{101})
            with self.assertRaises(ValueError):
                c.visible(0,{102})
        with patch.object(c.subprocess,'check_output',return_value=b''):
            with self.assertRaises(ValueError):
                c.visible(0,{101})

    def test_rgb(self):
        img = np.arange(256*256*3,dtype=np.uint8).reshape(256,256,3)
        self.assertNotEqual(c.view_hash(img),c.view_hash(img[::-1,::-1]))
        for bad in (np.zeros_like(img),img[:,:,0],img.astype(np.float32)):
            with self.assertRaises(ValueError):
                c.view_hash(bad)

    def test_views(self):
        roster, rows = {}, []
        for i in range(12):
            request = str(i)
            obs = dict(seed=i,bddl='b'*64,trace='c'*64,end='d'*64,
                       rgb=dict(zip(c.gate.CAMERAS,['e'*64,'f'*64])))
            roster[request] = dict(task=dict(request_id=request,instruction='x'),expected=obs)
            rows.append(dict(request=request,actual=dict(obs)))
        self.assertTrue(c.image_check(roster,rows))
        for bad in (rows[::-1], rows[:-1], rows[1:]+rows[:1]):
            with self.assertRaises(ValueError):
                c.image_check(roster,bad)
        rows[0]['actual']['rgb'] = dict(zip(c.gate.CAMERAS,['f'*64,'e'*64]))
        with self.assertRaisesRegex(ValueError,'different rgb'):
            c.image_check(roster,rows)


if __name__ == '__main__':
    unittest.main()
