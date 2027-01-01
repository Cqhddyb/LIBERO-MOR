"""Artificial protocol fixture, not a task policy. Chunk size: 20."""
import numpy as np


class Policy:
    def reset(self):
        self.index = 0

    def predict(self,obs):
        self.index += 1
        if self.index in (1,2,6,14):
            return None
        block = np.zeros((20,7),np.float32)
        block[:,2] = np.arange(20,dtype=np.float32)/64
        block[:,6] = np.float32(-0.375)
        return block
