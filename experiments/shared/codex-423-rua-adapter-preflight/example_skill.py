"""Artificial protocol fixture, not a task policy. Chunk size: 20."""
import numpy as np


class Policy:
    def reset(self):
        self.calls = 0

    def predict(self,obs):
        self.calls += 1
        block = np.zeros((20,7),np.float32)
        block[:,0] = np.float32(self.calls/16)
        block[:,6] = np.float32(0.625)
        return block
