"""Artificial two-layer clock test only."""
from time import sleep
import numpy as np


class Policy:
    def reset(self):
        self.i = 0

    def predict(self, obs):
        self.i += 1
        if self.i in (1, 3, 4):
            return None
        if self.i == 2:
            sleep(.17)
        return np.tile(np.array([-.125, 0., 0., 0., 0., 0., -.375], np.float32), (20, 1))
