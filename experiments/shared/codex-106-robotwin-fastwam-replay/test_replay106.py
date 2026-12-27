import unittest
from copy import deepcopy

from archive106 import encode, geometry, sha
from replay106 import replay


def frame(z):
    return dict(pot_pose=dict(p=[0.,0.,z], q=[1.,0.,0.,0.]), scene_contact_count=2,
                left_tcp_xyz=[0.,0.,0.], left_contact_xyz=[0.,0.,0.],
                right_tcp_xyz=[0.,0.,0.], right_contact_xyz=[0.,0.,0.])


class Robot:
    eval_success = False
    take_action_cnt = 0
    state = None

    def take_action(self, command, action_type):
        if self.eval_success or action_type != 'qpos':
            raise RuntimeError('invalid call')
        self.take_action_cnt += 1
        for z in command:
            self.state = frame(z)
            if self.check_success():
                self.eval_success = True
                return

    def check_success(self):
        return geometry(self.state)[1]['strict']


class TestReplay(unittest.TestCase):
    def setUp(self):
        self.robot = Robot()
        self.frames = [frame(z) for z in (.6, .9, .9)]
        self.actions = [dict(first=1, last=1, command=[.6], source='policy'),
                        dict(first=2, last=2, command=[.9,.8], source='policy'),
                        dict(first=3, last=3, command=[.9,.8], source='terminal_hold')]

    def play(self):
        return replay(self.robot, self.actions, self.frames, lambda r: deepcopy(r.state), list)

    def test_live_stop_and_hold(self):
        r = self.play()
        self.assertTrue(r['projection_match'])
        self.assertEqual(r['matched_prefix_sha256'], sha(encode(self.frames)))
        self.assertEqual(r['first_geometry_pass']['strict'], 2)
        self.assertEqual(r['hold_counts']['strict'], 1)

    def test_first_divergence(self):
        self.frames[1]['left_tcp_xyz'][0] = 1e-14
        r = self.play()
        self.assertFalse(r['projection_match'])
        self.assertEqual(r['matched_prefix_sha256'], sha(encode(self.frames[:1])))
        self.assertEqual(r['mismatch']['fields'], ['left_tcp_xyz'])
        self.assertEqual(self.robot.take_action_cnt, 2)

    def test_boundary(self):
        self.actions[0]['last'] = 2
        self.assertEqual(self.play()['mismatch']['reason'], 'command boundary')

    def test_cannot_fake_success(self):
        self.robot.check_success = lambda: True
        self.assertEqual(self.play()['mismatch']['reason'], 'native predicate')

    def test_cannot_advance_after_stop(self):
        self.actions[-1]['source'] = 'policy'
        self.assertEqual(self.play()['mismatch']['reason'], 'command start')
