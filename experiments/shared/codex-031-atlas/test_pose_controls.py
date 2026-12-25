import asyncio
import unittest
import numpy as np
import pose_controls as pc


class Tests(unittest.TestCase):
    def test_no_camera(self):
        source=dict(robot0_eef_pos=[0.,0.,1.],robot0_eef_quat=[0.,0.,0.,1.],robot0_gripper_qpos=[.03,-.03])
        sent=[]
        def step(u):
            sent.append(u)
            return source
        api=pc.Exam('public',source,step,rgb=False)
        q=pc.vertical(np.array([0.,.08,0.]),[0.,1.,0.,0.])
        receipts=asyncio.run(pc.execute(api,pc.program(np.array([-.2,-.1]),np.array([0.,.2]),.9,q,True)))
        self.assertEqual(receipts[-1],[260,20,280,0])
        self.assertEqual(len(sent),280)
        self.assertEqual([u[6] for u in sent],[-1]*80+[1]*140+[-1]*60)
        with self.assertRaisesRegex(pc.ToolError,'PERMISSION_DENIED'):
            asyncio.run(api.read(pc.RGB[0]))

    def test_prefix_and_motion(self):
        for axis in ([.08,0.,0.],[0.,.08,0.]):
            q=pc.vertical(np.array(axis),[0.,1.,0.,0.])
            v=2*np.dot(q[1:],axis)*np.array(q[1:])-axis
            self.assertAlmostEqual(abs(v[1]),.08)
        def route(receiver,basket):
            return list(pc.program(np.array([-.2,.13]),np.array(receiver),.90,q,basket))
        p,b=route([0.,.15],False),route([0.,-.15],True)
        self.assertEqual(p[:7],b[:7])
        self.assertNotEqual(p[7],b[7])
        points=[[0.,0.,0.],[0.,0.,.05],[0.,0.,.05],[0.,0.,.05],[.11,0.,.05]]
        self.assertEqual(pc.motion(points,[{'x':3}]*4,'x'),dict(lifted=3,carried=4))
        self.assertEqual(pc.motion(points,[{'x':3}]*2+[{},{}],'x'),dict(lifted=None,carried=None))

    def test_complete_only(self):
        with self.assertRaisesRegex(ValueError,'incomplete'): pc.report([])
        self.assertEqual(len({pc.key(pc.request(*p)) for p in pc.PLAN}),20)


if __name__=='__main__': unittest.main()
