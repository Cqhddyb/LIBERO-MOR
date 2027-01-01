"""Development control only. Both adapters consume a precommitted, altered motor file."""
from pathlib import Path
import numpy as np

WRITER = 'template'


class Policy:
    def reset(self):
        self.calls = 0
        self.data = np.fromfile(Path(__file__).with_name('motor.bin'), dtype='<f4').reshape(4,284,7)

    def predict(self, obs):
        k = self.calls
        self.calls += 1
        if WRITER == 'direct' and 0 <= k < 24:
            if k not in (12,13):
                return None
            start, width = 144+(k-12)*10, 10
        elif WRITER == 'skill' and 0 <= k < 22:
            start, width = k*12+(20 if k >= 12 else 0), 12
        else:
            raise ValueError('outside fixed route')
        item, height = obs['instruction'].split(' and lift it straight up by ')
        obj = ('grasp only the cream cheese', 'grasp only the macaroni and cheese').index(item)
        level = ('six','twelve').index(height.split(' centimeters ')[0])
        return self.data[obj*2+level,start:start+width].copy()
