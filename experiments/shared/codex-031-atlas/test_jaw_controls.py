import numpy as np
import unittest
from scipy.spatial.transform import Rotation
import jaw_controls as j


class Jaw(unittest.TestCase):
    def test_motion_frame(self):
        a=j.verify_robot()
        self.assertTrue(np.allclose(a,[0,1,0]))
        for current in ([1.,0.,0.,0.],[0.,1.,0.,0.]):
            q=j.orientation(a,current)
            rot=Rotation.from_quat(np.roll(q,-1))
            np.testing.assert_allclose(abs(rot.apply(a)),[0.,1.,0.],atol=1e-8)
            np.testing.assert_allclose(rot.apply([0,0,1]),[0.,0.,-1.],atol=1e-8)

    def test_wrong_axis(self):
        xml='''<mujoco><worldbody><body name="right_gripper" quat="1 0 0 0">'''+''.join(
          f'<body name="{n}finger" quat="1 0 0 0"><joint type="slide" axis="1 0 0"/></body>'
          for n in ('left','right'))+'</body></worldbody></mujoco>'
        with self.assertRaisesRegex(ValueError,'unverified'): j.axis(xml)

    def test_prior_unchanged(self):
        r=j.base()
        self.assertEqual(r['summary']['all']['executed']['strict'],0)
        self.assertFalse({j.key(j.pc.request(*p)) for p in j.pc.PLAN}&{x['key'] for x in r['rows']})
        with self.assertRaisesRegex(ValueError,'incomplete'):j.report([],r['rows'])


if __name__=='__main__': unittest.main()
