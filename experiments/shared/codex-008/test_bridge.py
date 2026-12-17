import unittest

import numpy as np

from bridge import Bridge, INPUTS


MOVE = dict(op='move', xyz=[.02, 0, 0], grip=-1, steps=2)


class Tests(unittest.TestCase):
    def setUp(self):
        self.obs = dict(done=True, reward=1, target='A', info={},
                        **{k: np.zeros(3) for k in INPUTS})
        self.actions = []

        def step(a):
            self.actions.append(a)
            self.obs['robot0_eef_pos'] += a[:3] * .05
            return self.obs

        self.bridge = Bridge('B', self.obs, step, budget=2)

    def test_no_leaks(self):
        obs = self.bridge.observation()
        self.assertEqual(set(obs), {*INPUTS, 'instruction', 'remaining'})
        self.assertEqual(obs['instruction'], 'B')
        obs[INPUTS[0]][0] = 1
        self.assertEqual(self.obs[INPUTS[0]][0], 0)

    def test_reject_before_execution(self):
        valid = [0.] * 7
        bad = [None, {}, {'op': 'exec'}, {'op': 'stop', 'arg': 1},
               dict(MOVE, steps=0), dict(MOVE, steps=3), dict(MOVE, steps=True),
               dict(MOVE, xyz=[2, 0, 0]), dict(MOVE, grip=True), dict(MOVE, grip=0)]
        for row in [[], [0]*6, [True]*7, [1.01]*7, ['0']*7, [float('nan')]*7, [float('inf')]*7]:
            bad.append(dict(op='actions', actions=[valid, row]))
        for size in [0, 3, 21]:
            bad.append(dict(op='actions', actions=[valid]*size))
        for req in bad:
            with self.subTest(req=req), self.assertRaises(ValueError):
                self.bridge.request(req)
        self.assertEqual((self.bridge.calls, self.bridge.steps, self.actions), (0, 0, []))

    def test_closed_loop_and_exhaustion(self):
        self.bridge.request(MOVE)
        np.testing.assert_allclose(self.actions[0], [.4, 0, 0, 0, 0, 0, -1])
        np.testing.assert_allclose(self.actions[1], [0]*6 + [-1], atol=1e-6)
        self.assertEqual(self.bridge.observation()['remaining'], 0)
        with self.assertRaises(ValueError):
            self.bridge.request(MOVE)

    def test_stop(self):
        self.bridge.request({'op': 'stop'})
        self.assertTrue(self.bridge.stopped)
        self.assertEqual((self.bridge.calls, self.bridge.steps), (1, 0))
        with self.assertRaises(ValueError):
            self.bridge.request(MOVE)


if __name__ == '__main__':
    unittest.main()
