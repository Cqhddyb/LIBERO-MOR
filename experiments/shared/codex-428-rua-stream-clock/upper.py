"""Synthetic deadline test only. Never connect to a device or evaluation task."""
from time import sleep
import numpy as np


class Policy:
    def reset(self):
        self.calls = 0

    def predict(self, obs):
        self.calls += 1
        if self.calls in (1, 4, 5):
            return None
        if self.calls == 2:
            sleep(.180)
        block = np.zeros((20,7),np.float32)
        block[:,2] = np.arange(20,dtype=np.float32)/64
        block[:,6] = -0.375
        return block
