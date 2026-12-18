import unittest

import numpy as np

from bridge_v2 import Bridge, INPUTS


def quat_mul(q1, q0):
    x0, y0, z0, w0 = q0
    x1, y1, z1, w1 = q1
    return np.asarray((x1*w0+y1*z0-z1*y0+w1*x0,
                       -x1*z0+y1*w0+z1*x0+w1*y0,
                       x1*y0-y1*x0+z1*w0+w1*z0,
                       -x1*x0-y1*y0-z1*z0+w1*w0))


def axisangle_quat(v):
    angle = np.linalg.norm(v)
    if angle < 1e-12:
        return np.array([0., 0., 0., 1.])
    return np.r_[v / angle * np.sin(angle/2), np.cos(angle/2)]


class Tests(unittest.TestCase):
    def setUp(self):
        self.obs = {
            "agentview_image": np.zeros((4, 4, 3), dtype=np.uint8),
            "robot0_eye_in_hand_image": np.ones((4, 4, 3), dtype=np.uint8),
            "robot0_eef_pos": np.array([0.1, -0.1, 0.2], dtype=np.float64),
            "robot0_eef_quat": np.array([0., 0., 0., 1.], dtype=np.float64),
            "robot0_gripper_qpos": np.array([0.02, 0.02], dtype=np.float64),
        }
        self.actions = []

        def step(action):
            self.actions.append(action.copy())
            self.obs["robot0_eef_pos"] = self.obs["robot0_eef_pos"] + action[:3] * 0.05
            self.obs["robot0_eef_quat"] = quat_mul(axisangle_quat(action[3:6] * 0.5), self.obs["robot0_eef_quat"])
            self.obs["robot0_gripper_qpos"][:] = 0.02 if action[6] < 0 else 0.0
            return self.obs

        self.bridge = Bridge("put the object in the basket", self.obs, step, budget=20)

    def test_observation_is_whitelisted_and_copied(self):
        obs = self.bridge.observation()
        self.assertEqual(set(obs), {*INPUTS, "instruction", "remaining", "steps", "call_index", "last_op", "last_status"})
        self.assertNotIn("done", obs)
        obs["robot0_eef_pos"][0] = 99
        self.assertEqual(self.bridge.observation()["robot0_eef_pos"][0], 0.1)

    def test_rejected_requests_do_not_advance_physics(self):
        bad = [
            {"op": "actions", "actions": [[0.0] * 6]},
            {"op": "actions", "actions": [[float("nan")] * 7]},
            {"op": "actions", "actions": [[1.1] * 7]},
            {"op": "pose", "xyz": [0., 0., 0.], "quat": [0., 0., 0., 0.], "grip": -1, "steps": 1},
            {"op": "pose", "xyz": [0., 0., 0.], "quat": [0., 0., 0., 1.], "grip": 0, "steps": 1},
            {"op": "say", "channel": "unknown", "text": "x"},
            {"op": "exec", "code": "1+1"},
        ]
        for req in bad:
            result = self.bridge.dispatch(req)
            self.assertFalse(result["ok"])
        self.assertEqual((self.bridge.steps, len(self.actions), self.bridge.accepted_calls), (0, 0, 0))
        self.assertEqual(self.bridge.rejected_calls, len(bad))

    def test_actions_meter_and_feedback(self):
        result = self.bridge.dispatch({"op": "actions", "actions": [[0.2, 0., 0., 0., 0., 0., -1]] * 3})
        self.assertTrue(result["ok"])
        self.assertEqual((result["executed_steps"], self.bridge.steps, self.bridge.calls), (3, 3, 1))
        np.testing.assert_allclose(self.bridge.observation()["robot0_eef_pos"][0], 0.13)
        self.assertEqual(result["observation"]["remaining"], 17)

    def test_pose_rotation_language_and_stop(self):
        target = np.array([0.1, -0.1, 0.2]) + np.array([0.02, 0., 0.])
        q = axisangle_quat(np.array([0., 0., np.deg2rad(15.)]))
        result = self.bridge.dispatch({"op": "pose", "xyz": target.tolist(), "quat": q.tolist(), "grip": -1, "steps": 4})
        self.assertTrue(result["ok"])
        np.testing.assert_allclose(self.bridge.observation()["robot0_eef_pos"], target, atol=1e-8)
        np.testing.assert_allclose(self.bridge.observation()["robot0_eef_quat"], q, atol=1e-8)
        self.assertTrue(self.bridge.dispatch({"op": "say", "channel": "progress", "text": "pose reached"})["ok"])
        self.assertEqual(self.bridge.messages[0]["channel"], "progress")
        self.assertTrue(self.bridge.dispatch({"op": "stop"})["ok"])
        self.assertTrue(self.bridge.stopped)
        self.assertFalse(self.bridge.dispatch({"op": "actions", "actions": [[0.]*7]})["ok"])
        self.assertEqual(self.bridge.steps, 4)


if __name__ == "__main__":
    unittest.main()
