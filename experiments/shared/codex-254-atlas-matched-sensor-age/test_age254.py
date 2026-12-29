from collections import deque
from copy import deepcopy
import unittest
import numpy as np

import plan254 as plan
from plan254 import age
from vla_diag import contract


def view():
    return {age.CAM:np.zeros((256,256,3),np.uint8), age.WRIST:np.zeros((256,256,3),np.uint8),
            age.POS:np.zeros(3),age.QUAT:np.array([0.,0.,0.,1.]),age.FINGERS:np.zeros(2),age.TEXT:'pick'}


class Fake:
    def __init__(self,h=10):
        self.spec = contract(dict(name='synthetic',revision='0',wrist=True,uses_language=True,
                                  uses_proprio=True,horizon=h))
        self.queue = deque()
        self.seen = []

    def reset(self):
        self.queue.clear()

    def predict(self,x):
        self.seen.append((int(x[age.CAM][0,0,0]),int(x[age.WRIST][0,0,0]),*x[age.POS].tolist()))
        return np.zeros((self.spec['native_replan_horizon'],7),np.float32),0.


class Cases(unittest.TestCase):
    def test_real_roster_not_outcome_sampled(self):
        plan_data,s = plan.locked()
        self.assertEqual(s,'702aef7eaca1073bb194cdaf4fc9910509e07929d323eadff74d5573d2c2ea2a')
        self.assertEqual(len({j['key'] for j in plan_data['jobs']}),378)
        for i in (0,1,2,3,4,5,374,377):
            _,_,r,j = plan.branch(i)
            self.assertEqual(j['source'],r['source'])
            self.assertEqual(j['mode'],plan.MODES[i%3])
        for i in (True,-1,378):
            with self.assertRaises((ValueError,RuntimeError)):
                plan.branch(i)

    def test_both_horizons_no_alias_no_extra_reads(self):
        for h in (10,12):
            for mode in plan.MODES:
                client = Fake(h)
                x = age.ExpiredOnce(client,mode,'pick')
                x.reset()
                # Mutate the same arrays between decisions, as a camera with a reusable buffer might.
                obs = view()
                for t in range(1,281,h):
                    v = t%256
                    for k in (age.CAM,age.WRIST):
                        obs[k].fill(v)
                    obs[age.POS].fill(v)
                    x.predict(obs)
                    expected = [v]*5
                    if t==121:
                        expected[{'external':0,'wrist':1,'eef_y':3}[mode]] = 61
                    self.assertEqual(client.seen[-1],tuple(expected))
                    self.assertTrue((obs[age.POS]==v).all() and (obs[age.CAM]==v).all() and (obs[age.WRIST]==v).all())
                tape = np.zeros((280,7),np.float32)
                receipt = x.finish(tape)
                self.assertEqual(len(receipt['packets']),len(range(1,281,h)))
                self.assertTrue(receipt['inputs']['adapter_changed'])
                self.assertEqual(receipt['inputs']['changed_pixels'],None if mode=='eef_y' else 65536)
                tape[-1,0] = -0.
                with self.assertRaises(ValueError):
                    x.finish(tape)
                with self.assertRaises(ValueError):
                    x.predict(obs)
                with self.assertRaises(ValueError):
                    x.reset()

    def test_equal_readings_do_not_imply_a_changed_input(self):
        for mode in plan.MODES:
            _,data = age.apply(view(),view(),mode,Fake().spec)
            self.assertFalse(data['wire_changed'] or data['adapter_changed'])

    def test_wire_not_model_input(self):
        a,b = view(),view()
        a[age.POS][1] = 1
        b[age.POS][1] = 1+1e-12
        _,data = age.apply(a,b,'eef_y',Fake().spec)
        self.assertTrue(data['wire_changed'])
        self.assertFalse(data['adapter_changed'])

    def test_reject_wrong_field_and_hidden_inputs(self):
        a,b = view(),view()
        a[age.POS][:] = 3
        _,data = age.apply(a,b,'eef_y',Fake().spec)
        for i in (0,1,2):
            broken = deepcopy(data)
            broken['sent'][age.POS][i] = 'a'*64
            with self.assertRaises(ValueError):
                age.validate(broken,'eef_y')
        for extra in (dict(reward=1),dict(instruction='other'),{age.CAM:np.ones(3)}):
            with self.assertRaises(ValueError):
                age.apply(a,dict(b,**extra),'eef_y',Fake().spec)

    def test_reset_queue_and_nc(self):
        for key,val in [('native_replan_horizon',11),('uses_proprio',False),('rgb_views',[age.CAM])]:
            c = Fake()
            c.spec[key] = val
            with self.assertRaises(ValueError):
                age.ExpiredOnce(c,'external','pick')
        c = Fake()
        x = age.ExpiredOnce(c,'wrist','pick')
        with self.assertRaises(ValueError):
            x.predict(view())
        x.reset()
        c.queue.append(None)
        with self.assertRaises(ValueError):
            x.predict(view())
        with self.assertRaises(ValueError):
            x.finish(np.zeros((280,7)))

    def test_camera_audit(self):
        old = view()
        old[age.WRIST][2,2,:] = 1
        _,data = age.apply(old,view(),'wrist',Fake().spec)
        self.assertEqual(data['changed_pixels'],1)
        for key,val in [('changed_pixels',0),('zero_packet','c'*64),('wire_changed',False),('adapter_changed',False)]:
            with self.assertRaises(ValueError):
                age.validate(dict(data,**{key:val}),'wrist')


if __name__=='__main__':
    unittest.main()
