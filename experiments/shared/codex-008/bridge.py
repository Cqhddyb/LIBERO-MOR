"""Evaluator-side dispatcher. Only observation() data crosses the agent boundary."""
import numpy as np


INPUTS = ('agentview_image', 'robot0_eye_in_hand_image', 'robot0_eef_pos',
          'robot0_eef_quat', 'robot0_gripper_qpos')


def vector(x, size, bound):
    if type(x) is not list or len(x) != size or not all(
            type(v) in (int, float) and -bound <= v <= bound for v in x):
        raise ValueError('invalid vector')
    return np.asarray(x, dtype=np.float64)


class Bridge:
    def __init__(self, instruction, obs, step, budget=280):
        if type(budget) is not int or not 1 <= budget <= 280:
            raise ValueError('invalid budget')
        self.instruction, self._obs, self._step = instruction, obs, step
        self.budget, self.steps, self.calls = budget, 0, 0
        self.stopped = False

    def observation(self):
        return dict(instruction=self.instruction, remaining=self.budget - self.steps,
                    **{key: self._obs[key].copy() for key in INPUTS})

    def request(self, req):
        if self.stopped or self.steps == self.budget:
            raise ValueError('episode ended')
        if type(req) is not dict:
            raise ValueError('expected an object')
        op = req.get('op')
        if op == 'stop' and set(req) == {'op'}:
            self.calls += 1
            self.stopped = True
            return
        if op == 'actions' and set(req) == {'op', 'actions'}:
            actions = req['actions']
            if type(actions) is not list or not 1 <= len(actions) <= 20:
                raise ValueError('invalid block')
            block = [vector(a, 7, 1).astype(np.float32) for a in actions]
            n = len(block)
        elif op == 'move' and set(req) == {'op', 'xyz', 'grip', 'steps'}:
            xyz = vector(req['xyz'], 3, 1)
            n, grip = req['steps'], req['grip']
            if type(grip) is not int or grip not in (-1, 1):
                raise ValueError('invalid gripper')
        else:
            raise ValueError('unknown command or fields')
        if type(n) is not int or not 1 <= n <= min(20, self.budget - self.steps):
            raise ValueError('invalid duration')
        self.calls += 1
        for i in range(n):
            if op == 'move':
                delta = (xyz - self._obs['robot0_eef_pos']) / .05
                action = np.r_[np.clip(delta, -1., 1.), 0., 0., 0., grip].astype(np.float32)
            else:
                action = block[i]
            self._obs = self._step(action)
            self.steps += 1
