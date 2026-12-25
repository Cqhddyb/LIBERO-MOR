"""AT09a. Tests use public data paths and a deterministic, instrumented step callback."""
import math
import unittest
from pathlib import Path
import sys
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3]/'scripts'))
from vla_diag_atlas_rua import Exam, ToolError, RGB, INPUTS, Bridge


def pose(value):
    return {'right_ee': {'action_type':'pose', 'values':value}}


class Interface(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        p = np.zeros((256,256,3),np.uint8)
        p[-1,-1] = [2,5,8]
        self.obs = dict(zip(INPUTS, [p,p+3,[.2,-.1,1.1],[0.,0.,0.,1.],[.04,-.04]]))
        self.obs.update(success=True, target_xyz=[1,2,3], seed=42, reward=1)
        self.calls = []
        self.api = Exam('place it', self.obs, self.step, budget=24)
        self.ref = (await self.api.read('exam/frame',capture_ref=True)).result[1]
        self.basis = dict(ref=self.ref,source='explicit')
        self.target = [.21,-.12,1.13,math.cos(.1),0,0,math.sin(.1),0]

    def step(self,u):
        self.calls.append(u)
        return self.obs

    async def test_public_batch(self):
        fields,ref = (await self.api.read(list(self.api.policy_available_keys),capture_ref=True)).result
        self.assertEqual(fields['exam/phase'],'exam')
        self.assertEqual(fields['view/arms']['robot']['right'], dict(pose=[.2,-.1,1.1,1.,0.,0.,0.],gripper=1.))
        self.assertEqual(fields[RGB[1]].shape,(1,256,256,3))
        self.assertEqual(fields[RGB[1]][0,0,0].tolist(),[5,8,11])
        fields[RGB[0]].fill(0)
        self.obs[INPUTS[0]].fill(255)
        self.assertEqual((await self.api.read(RGB[0],ref=ref)).result[0,0,0].tolist(),[2,5,8])
        for key in ('reward','exam/seed','target_xyz','success','sensor/agentview/depth','view/kinematics'):
            with self.assertRaisesRegex(ToolError,'PERMISSION_DENIED'):
                await self.api.read(['exam/frame',key],capture_ref=True)
        for keys in ([],['exam/frame']*2,[{}]):
            with self.assertRaisesRegex(ToolError,'INVALID_REQUEST'): await self.api.read(keys)
        self.assertFalse(self.calls)

    async def test_pose_differential(self):
        vals = []
        shifted = {**self.obs, 'robot0_eef_pos':np.array([.2,-.1,1.1])-np.array([0.,0.,1.])}
        direct = Bridge('same',shifted,lambda u: (vals.append(u),shifted)[1])
        direct.request(dict(op='pose',xyz=[.21,-.12,1.13-1],quat=[0,0,math.sin(.1),math.cos(.1)],grip=1,steps=3))
        r = await self.api.action(groups=pose(self.target),decision_basis=self.basis,steps=3)
        np.testing.assert_array_equal(vals,self.calls)
        np.testing.assert_allclose(vals[0],[.2,-.4,.6,0,0,.4,1],atol=1e-6)
        self.assertEqual(r.result['decision_frame'],0)
        self.assertEqual(r.result['first_control_frame'],1)
        self.assertEqual(r.result['executed_steps'],3)
        self.assertEqual(r.result['end_frame'],3)
        self.assertEqual(r.result['budget_after'],dict(used=3,remaining=21,limit=24))
        end = r.result['observation_ref']
        self.assertEqual((await self.api.read('exam/frame',ref=end)).result,3)
        await self.api.action(groups=pose(self.target[:-1]+[1]),decision_basis=dict(ref=end,source='explicit'))
        self.assertEqual(self.calls[-1][-1],-1)

    async def test_read_only_receipt(self):
        r = await self.api.action(groups=pose(self.target),decision_basis=self.basis,steps=2)
        r.result['budget_after']['remaining']=99
        status=(await self.api.request.status(r.id)).result
        self.assertEqual(status['receipt']['budget_after']['remaining'],22)
        self.assertNotIn('observation_ref',status['receipt'])
        self.assertEqual((await self.api.request.status(r.id)).result,status)
        self.assertEqual((await self.api.request.status('absent')).result['executed_steps'],None)
        self.assertEqual(len(self.calls),2)

    async def test_references(self):
        other=Exam('same',self.obs,self.step)
        with self.assertRaisesRegex(ToolError,'INVALID_REQUEST'):
            await other.action(groups=pose(self.target),decision_basis=self.basis)
        with self.assertRaisesRegex(ToolError,'FRAME_EXPIRED'): await self.api.read(RGB[0],ref=self.ref)
        await self.api.action(groups=pose(self.target),decision_basis=self.basis)
        with self.assertRaisesRegex(ToolError,'FRAME_EXPIRED'):
            await self.api.action(groups=pose(self.target),decision_basis=self.basis)
        self.assertEqual(len(self.calls),1)

    async def test_invalid_block(self):
        for wrong in (self.target[:3]+[0]*5, self.target[:-1]+[.9], [self.target], self.target+[1],
                      [float('nan')]+self.target[1:], self.target[:-1]+[True], [5]+self.target[1:]):
            with self.assertRaisesRegex(ToolError,'INVALID_REQUEST'):
                await self.api.action(groups=pose(wrong),decision_basis=self.basis)
        for steps in (0,-1,True,21,1.5):
            with self.assertRaisesRegex(ToolError,'INVALID_REQUEST'):
                await self.api.action(groups=pose(self.target),decision_basis=self.basis,steps=steps)
        with self.assertRaisesRegex(ToolError,'TOOL_UNAVAILABLE'):
            await self.api.action(groups={'joint':{}},decision_basis=self.basis)
        self.assertFalse(self.calls)

    async def test_budget_and_declaration(self):
        r=await self.api.action(groups=pose(self.target),decision_basis=self.basis,steps=20)
        self.basis['ref']=r.result['observation_ref']
        with self.assertRaisesRegex(ToolError,'STEP_LIMIT'):
            await self.api.action(groups=pose(self.target),decision_basis=self.basis,steps=5)
        self.assertEqual(len(self.calls),20)
        await self.api.action(groups=pose(self.target),decision_basis=self.basis,steps=4)
        self.assertEqual((await self.api.read('exam/step_budget')).result['remaining'],0)
        final=(await self.api.read('exam/frame', capture_ref=True)).result[1]
        with self.assertRaisesRegex(ToolError,'STEP_LIMIT'):
            await self.api.action(groups=pose(self.target),decision_basis=dict(ref=final,source='explicit'))
        self.assertEqual((await self.api.done()).result,{'declared':'done'})
        with self.assertRaisesRegex(ToolError,'SCENE_CLOSED'): await self.api.give_up()
        with self.assertRaisesRegex(ToolError,'SCENE_CLOSED'): await self.api.read('exam/frame')
        self.assertEqual(len(self.calls),24)

    async def test_interrupted(self):
        def fail(u):
            self.calls.append(u)
            if len(self.calls)==2: raise RuntimeError('private payload')
            return self.obs
        api=Exam('same',self.obs,fail)
        basis=dict(ref=(await api.read('exam/frame',capture_ref=True)).result[1],source='explicit')
        with self.assertRaisesRegex(ToolError,'BACKEND_ERROR') as ctx:
            await api.action(groups=pose(self.target),decision_basis=basis,steps=3)
        rec=(await api.request.status(ctx.exception.response.id)).result['receipt']
        self.assertEqual(rec['execution_state'],'unknown')
        self.assertIsNone(rec['executed_steps'])
        self.assertEqual(rec['confirmed_steps'],1)
        self.assertNotIn('private',str(rec))
        with self.assertRaisesRegex(ToolError,'SCENE_CLOSED'):
            await api.action(groups=pose(self.target),decision_basis=basis)
        self.assertEqual(len(self.calls),2)


if __name__=='__main__': unittest.main()
