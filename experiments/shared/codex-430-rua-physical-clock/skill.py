"""Artificial delayed skill only."""
from time import sleep
import numpy as np


class Policy:
    def reset(self):
        self.i = 0

    def predict(self, obs):
        self.i += 1
        if self.i == 2:
            sleep(.13)
        return np.tile(np.array([.25, 0., 0., 0., 0., 0., .625], np.float32), (20, 1))
