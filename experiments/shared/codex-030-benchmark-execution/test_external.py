"""Model-side input tests, without LeRobot, CUDA or simulator imports."""
import unittest
import numpy as np
from smolvla_external import image, state8


class ExternalTest(unittest.TestCase):
    def test_camera_axes_and_no_channel_flip(self):
        rgb = np.arange(18, dtype=np.uint8).reshape(2, 3, 3)
        result = image({'rgb': rgb}, 'rgb')
        self.assertEqual(result.shape, (3, 2, 3))
        self.assertTrue(result.flags.c_contiguous)
        np.testing.assert_array_equal(result[:, 0, 0], rgb[-1, -1])
        np.testing.assert_array_equal(result[:, -1, -1], rgb[0, 0])

    def test_axis_angle_and_fingers(self):
        obs = dict(robot0_eef_pos=[1, 2, 3], robot0_gripper_qpos=[.1, -.1], robot0_eef_quat=[0, 1, 0, 0])
        np.testing.assert_allclose(state8(obs), [1, 2, 3, 0, np.pi, 0, .1, -.1])
        for w in (0, 1, -1):
            obs['robot0_eef_quat'] = [0, 0, 0, w]
            np.testing.assert_array_equal(state8(obs)[3:6], np.zeros(3))
