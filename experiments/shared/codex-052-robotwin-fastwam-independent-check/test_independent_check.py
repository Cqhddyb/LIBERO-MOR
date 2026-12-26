from __future__ import annotations

import unittest
from types import SimpleNamespace

from run_fastwam_independent_check import inspect_lift_pot


class _Pose:
    p = [0.0, 0.0, 0.9]
    q = [1.0, 0.0, 0.0, 0.0]


class _Pot:
    def get_pose(self):
        return _Pose()

    def get_contact_point(self, index):
        return [0.0, 0.0, 0.9]


class _Robot:
    def get_left_tcp_pose(self):
        return [0.0, 0.0, 0.9, 1.0, 0.0, 0.0, 0.0]

    def get_right_tcp_pose(self):
        return [0.0, 0.0, 0.9, 1.0, 0.0, 0.0, 0.0]


class _Scene:
    def get_contacts(self):
        return []


class IndependentCheckTest(unittest.TestCase):
    def test_lift_pot_snapshot_is_independent_of_official_flag(self):
        env = SimpleNamespace(pot=_Pot(), robot=_Robot(), scene=_Scene())
        snap = inspect_lift_pot(env, official_check=False, physical_frame=3)
        self.assertTrue(snap["components"]["strict"])
        self.assertTrue(snap["components"]["relaxed"])
        self.assertTrue(snap["components"]["weak"])
        self.assertFalse(snap["official_check_return"])
        self.assertEqual(snap["scene_contact_count"], 0)

    def test_snapshot_fails_closed_when_geometry_is_missing(self):
        env = SimpleNamespace(pot=None, robot=_Robot(), scene=_Scene())
        snap = inspect_lift_pot(env, official_check=True)
        self.assertFalse(snap["components"]["strict"])
        self.assertIsNone(snap["pot_height_m"])


if __name__ == "__main__":
    unittest.main()
