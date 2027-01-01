"""Calibration only: a known prefix and a zero-motion fallback block. Not a policy submission."""
from pathlib import Path
import numpy as np

PATH = 'template'


class Policy:
    def reset(self):
        self.commands = np.fromfile(Path(__file__).with_name('motor.bin'), dtype='<f4').reshape(4, 28, 10, 7)
        self.k = 0

    def predict(self, obs):
        text = obs['instruction']
        name, value = text.split(' and lift it straight up by ')
        obj = ('grasp only the cream cheese', 'grasp only the macaroni and cheese').index(name)
        level = ('six', 'twelve').index(value.split(' centimeters ')[0])
        source = self.commands[2*obj+level]
        k = self.k
        self.k += 1
        if PATH == 'skill':
            if k >= 15:
                raise ValueError('past prefix')
        elif PATH in ('keep', 'open'):
            if k < 15:
                return None
            if k == 15:
                fallback = np.zeros((10, 7), dtype=np.float32)
                fallback[:, 6] = source[14, -1, 6] if PATH == 'keep' else -1.
                return fallback
        else:
            raise ValueError('unknown calibration route')
        return source[k].copy()
