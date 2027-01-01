"""Delegate a requested prefix, then lift directly. This is not a vision model."""
from skill import motors, parse
import numpy as np


class Policy:
    def reset(self):
        self.lift = motors()[:,120:145].copy()
        self.calls = 0

    def predict(self, obs):
        obj, duration = parse(obs)
        cursor = (self.calls-duration)*10
        self.calls += 1
        if cursor < 0:
            return None
        block = np.zeros((10,7), dtype=np.float32)
        block[:,6] = 1
        count = max(0,min(10,25-cursor))
        block[:count] = self.lift[obj,cursor:cursor+count]
        return block
