"""Synthetic controls: no policy, simulation, images, or privileged state."""
import gzip
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import run279 as r
from run279 import early


class Tests(unittest.TestCase):
    def setUp(self):
        self.tape = np.linspace(-.91,.813,280*7,dtype='<f4').reshape(280,7)
        self.tape[:,6] = 0
        self.obs = dict(robot0_eef_pos=np.zeros(3),robot0_eef_quat=np.array([0.,0.,0.,1.]),
                        robot0_gripper_qpos=np.zeros(2))
        self.stream = []

    def step(self,v):
        self.stream.append(v.copy())
        return self.obs

    def test_acknowledged_only(self):
        self.tape[:14,6] = [-1,-1,-1,1,1,0,1,1,1,-1,0,-1,-1,-.219]
        self.assertEqual(early.trigger(self.tape),14)
        data = self.tape.tobytes()
        actual = early.drive('unit',self.obs,self.step,self.tape)
        self.assertEqual(actual,r.control(14))
        self.assertEqual((actual['skill'],actual['direct']),(14,266))
        self.assertEqual(self.tape.tobytes(),data)
        sent = np.stack(self.stream)
        self.assertEqual(sent.tobytes(),early.hold(self.tape,14).tobytes())
        self.assertEqual(sent[:14].tobytes(),self.tape[:14].tobytes())
        self.assertEqual(sent[14:,:6].tobytes(),bytes(266*6*4))
        self.assertEqual(sent[14:,6].tobytes(),self.tape[13,6].tobytes()*266)

    def test_reference_is_separate(self):
        self.tape[:6,6] = [1,1,1,-1,-1,-1]
        self.tape[10,6] = -0.
        with patch.object(early.Opening,'observe',side_effect=AssertionError):
            log = early.drive('unit',self.obs,self.step,self.tape,privileged=lambda:len(self.stream)==11)
        self.assertEqual(log,r.control(11))
        self.assertEqual(np.stack(self.stream)[11:,6].tobytes(),np.float32(-0.).tobytes()*269)

    def test_no_op(self):
        for stop in (None,280):
            if stop:
                self.tape[-6:,6] = [1,1,1,-1,-1,-1]
            self.assertEqual(early.trigger(self.tape),stop)
            self.assertEqual(early.hold(self.tape,stop).tobytes(),self.tape.tobytes())

    def test_invalid(self):
        for data in (self.tape[:-1],self.tape.astype('d'),self.tape+np.nan,self.tape+2):
            with self.assertRaises(ValueError):
                early.drive('unit',self.obs,self.step,data)
        for t in (False,0,281,4.5):
            with self.assertRaises(ValueError):
                early.hold(self.tape,t)
        self.assertFalse(self.stream)
        rule = early.Opening()
        for k in [1]*3+[-1]*3:
            rule.observe(k)
        with self.assertRaises(ValueError):
            rule.observe(1)

    def test_unauthorized(self):
        host = early.Hybrid('unit',self.obs,self.step,budget=280)
        with host.delegate(280,frame=0) as lease:
            with self.assertRaises(ValueError):
                host.release(object(),'completed')
            with self.assertRaises(ValueError):
                host.submit([[0.]*7],frame=0)
            self.assertFalse(self.stream)
            host.release(lease,'completed')
        with self.assertRaises(ValueError):
            host.submit([[0.]*7],frame=0,lease=lease)
        self.assertEqual(host.remaining,280)

    def test_roster(self):
        assignment = r.order('pilot',None)
        self.assertEqual(r.api.pin(assignment),'184cfeb07dd9f06d2f71c89fc6c34e5ba47ce945b4a00c9b928f431358f9c769')
        self.assertEqual(assignment['ids']+r.order('rest','c'*64)['ids'],list(range(126)))
        self.assertEqual(len({(r.entry(k)[0]['mode'],r.entry(k)[0]['source']) for k in range(4)}),4)
        for args in [('pilot','a'*64),('rest',None),('rest','no'),('other','a'*64)]:
            with self.assertRaises(ValueError):
                r.order(*args)

    def test_permuted_order(self):
        data = json.loads(gzip.decompress((r.HERE/'plan.json.gz').read_bytes()))
        data['order'].reverse()
        with patch.object(r.plan.gzip,'decompress',return_value=r.encode(data)+b'\n'):
            with self.assertRaises(ValueError):
                r.plan.locked.__wrapped__()

    def test_prefix_and_receipt(self):
        j,_,_ = r.entry(0)
        t = j['trigger']
        ref = ['a']*280
        states = ref[:t]+['b']*(280-t)
        physical = dict(commands_sha256=j['commands'],states_sha256=r.api.pin(states),end='b',
                        process={'terminal':{'strict_first':None}})
        with patch.object(r,'entry',return_value=({**j,'states':r.api.pin(ref[:t])},{},{})):
            self.assertEqual(r.receipt(0,ref,states,physical,r.control(t))['first_state_change'],t+1)
            with self.assertRaises(ValueError):
                r.receipt(0,ref,states,physical,r.control(t+1))
            ref[t-1]='x'
            with self.assertRaises(ValueError):
                r.receipt(0,ref,states,physical,r.control(t))


if __name__=='__main__':
    unittest.main()
