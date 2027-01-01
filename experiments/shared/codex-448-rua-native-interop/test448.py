"""Synthetic codec checks and public linkage negatives; no real requests."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import private448 as p
from private448 import codec as c


def example():
    img = np.arange(256*256*3,dtype=np.uint8).reshape(256,256,3)
    return dict(instruction='hold for one second',agentview_image=img,robot0_eye_in_hand_image=255-img,
                robot0_eef_pos=np.array([.3,-.15,.951],'f'),robot0_eef_quat=np.array([1,0,0,0],'f'),
                robot0_gripper_qpos=np.array([-.01,.02],'f'))


class Test(unittest.TestCase):
    def test_conversion(self):
        obs = example()
        native = c.convert(obs,source=c.RUA,target=c.NATIVE)
        self.assertEqual(native['instruction'],obs['instruction'])
        for k in c.VIEWS:
            np.testing.assert_array_equal(native[k][0],obs[k][255])
            self.assertTrue(native[k].flags.c_contiguous)
        back = c.convert(native,source=c.NATIVE,target=c.RUA)
        for k in (*c.STATE,*c.VIEWS):
            self.assertFalse(np.shares_memory(native[k],obs[k]))
            self.assertEqual(obs[k].tobytes(),back[k].tobytes())
        packet = p.window.runtime.wire(p.observe(back['instruction'],back))
        self.assertEqual(p.identity(p.body(packet)),p.identity(obs))
        with self.assertRaises(ValueError): p.body(packet[:-1])

    def test_reject_input(self):
        for fragment in (dict(reward=1),dict(robot0_eef_pos=np.zeros(3)),dict(instruction=''),
                         dict(robot0_eef_quat=np.zeros(4,'f')),dict(agentview_image=np.zeros((256,256,4),'B'))):
            with self.assertRaises(ValueError): c.convert(dict(example(),**fragment),source=c.RUA,target=c.NATIVE)
        with self.assertRaises(ValueError): c.convert(example(),source=c.RUA,target=c.RUA)

    def test_continuous(self):
        obs = np.array([[-.5,-.499,.5,.499,-1.,0.,.375]],'f')
        x = c.actions(obs,horizon=1)
        self.assertEqual(x.tobytes(),obs.tobytes())
        self.assertFalse(np.shares_memory(obs,x))
        r = p.contrast(x)
        self.assertEqual(r['quantized'],p.sha(np.array([[-1,0,1,0,-1,0,0]],'<f4').tobytes()))
        self.assertEqual([r['loss'][k]['values'] for k in p.pub.GROUPS],[3,1,1])
        with self.assertRaises(ValueError): c.actions(x,horizon=2)
        for bad in [np.inf,np.nan,1.01]:
            x[-1,-1] = bad
            with self.assertRaises(ValueError): c.actions(x,horizon=1)

    def test_linkage(self):
        doc = p.pub.read(p.pub.HERE/'ledger.json')
        with patch.object(p.pub,'sealed',return_value=p.pub.sealed()):
            self.assertEqual(p.digest(p.pub.check(doc)),
                             '8fcbb44fb9efd71032c8c2b3ee1cbedbf4519c806357cafdab326fddc53f11c7')
            for field,value in [('packet','e'*64),('reuse','e'*64),('returned','e'*64),('continuous','e'*64),
                                ('t',1),('ticks',11),('loss',{}),('omission',{})]:
                d = deepcopy(doc)
                d['rows'][0][field] = value
                with self.assertRaises(ValueError): p.pub.check(d)
            doc['cache']['captures'] += 1
            with self.assertRaises(ValueError): p.pub.check(doc)

if __name__ == '__main__': unittest.main()
