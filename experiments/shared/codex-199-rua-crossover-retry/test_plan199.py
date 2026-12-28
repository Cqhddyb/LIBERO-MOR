from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

import run199 as run
from plan199 import host, old, previous, slots, ticket


class TestPanel(unittest.TestCase):
    def test_locked(self):
        doc,pin = run.panel.locked()
        self.assertEqual(pin,'5632f09c19a12f17253de6b8213a9dbc55812b66820083ea09103bf4034148c0')
        self.assertEqual(len(previous()),92)
        all_ids = [i for s in range(-1,8) for i in slots(s)]
        self.assertEqual(sorted(all_ids),list(range(42))+list(range(44,48)))
        self.assertEqual(slots(-1),[0,1])
        for i in (42,43,False,-1,48):
            self.assertRaises(ValueError,ticket,i)
        self.assertEqual(len({ticket(i)['key'] for i in all_ids}),46)
        for i in all_ids:
            self.assertRaises(ValueError,run.panel.check,i,previous()[2*i+1])

    def test_no_resubmit(self):
        with TemporaryDirectory() as tmp:
            d = Path(tmp)/'run'
            self.assertEqual(run.authorize(d,-1,None),[0,1])
            d.mkdir()
            self.assertRaises(ValueError,run.authorize,d,-1,None)
            self.assertRaises(FileNotFoundError,run.authorize,d,0,'0'*64)

    def test_clipped_native_result(self):
        seen,calls = [],[]
        def obs():
            return dict(frame=len(seen),robot0_eef_pos=np.zeros(3),robot0_eef_quat=np.array([0.,0.,0.,1.]),
                        robot0_gripper_qpos=np.zeros(2))
        def step(u):
            seen.append(u)
            return obs()
        def predict(o,text):
            self.assertEqual(text,'do it')
            calls.append(o['frame'])
            return '2'*64,(np.arange(84,dtype=np.float32)/100).reshape(12,7)
        a,w = host.execute('do it',obs(),step,np.zeros((280,7),np.float32),'retry',
                           lambda:self.assertEqual(len(seen),280),predict,chunk=12)
        self.assertEqual(calls,list(range(280,560,12)))
        self.assertEqual(len(seen),560)
        self.assertEqual([q['size'] for q in w['queries']],[12]*23+[4])
        self.assertEqual(w['grants'],52)
        last = w['queries'][-1]
        self.assertEqual(last['applied'],host.digest(a[-4:]))
        self.assertEqual(last['native'],host.digest(a[280:292]))
        self.assertRaises(ValueError,host.verify,w,'retry',w['prefix'])
        for k,v in [('frame',552),('size',12),('native',last['applied']),('applied',last['native'])]:
            before,last[k] = last[k],v
            self.assertRaises(ValueError,host.verify,w,'retry',w['prefix'],chunk=12)
            last[k] = before

    def test_unsupported_cadence(self):
        for branch,n in [('retry',11),('retry',12.),('hold',12)]:
            self.assertRaises(ValueError,host.schedule,branch,n)
        self.assertEqual(old.host.schedule('hold',10)[-1],(550,10,'direct'))
