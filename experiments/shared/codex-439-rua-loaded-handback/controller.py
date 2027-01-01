"""Template for a deliberately simple text-selected motor library, not an autonomous planner."""
from pathlib import Path
import numpy as np

MODE = 'template'


class Policy:
    def reset(self):
        self.motor = np.fromfile(Path(__file__).with_name('motor.bin'), dtype='<f4').reshape(4, 28, 10, 7)
        self.t = 0

    def predict(self, obs):
        name, value = obs['instruction'].split(' and lift it straight up by ')
        obj = ('grasp only the butter', 'grasp only the chocolate pudding').index(name)
        high = ('six', 'twelve').index(value.split(' centimeters ')[0])
        k = self.t
        self.t += 1
        if MODE in ('hybrid', 'fault') and k < 15:
            return None
        if MODE not in ('direct', 'skill', 'hybrid', 'fault') or (MODE == 'skill' and k >= 15):
            raise ValueError('unknown path')
        block = self.motor[2*obj+high, k].copy()
        if MODE == 'fault' and k == 15:
            block[:, 6] = -1.
        return block
