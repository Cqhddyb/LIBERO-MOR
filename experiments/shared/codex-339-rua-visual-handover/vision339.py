"""One-frame receiver classifier. No scene metadata, simulator or actor feedback."""
from hashlib import sha256

import numpy as np


def features(rgb):
    if type(rgb) is not bytes or len(rgb) != 256*256*3:
        raise ValueError('one 256 x 256 RGB frame required')
    # [tile row, pixel row, tile column, pixel column, channel]
    return np.frombuffer(rgb, np.uint8).reshape(16,16,16,16,3).sum((1,3), dtype=np.int64)


class Centers:
    """Sum rather than average: no rounding or machine-dependent BLAS decisions."""
    def __init__(self, examples):
        if len(examples) not in (4,6):
            raise ValueError('expected two or three pairs')
        self.count = len(examples)//2
        self.sums = np.zeros((2,16,16,3), dtype='<i8')
        counts = [0,0]
        for rgb, swapped in examples:
            if type(swapped) is not bool:
                raise ValueError('non-boolean label')
            counts[int(swapped)] += 1
            self.sums[int(swapped)] += features(rgb)
        if counts != [self.count]*2:
            raise ValueError('unbalanced training')
        self.sums.flags.writeable = False

    def fingerprint(self):
        return sha256(bytes([self.count])+self.sums.tobytes()).hexdigest()

    def distances(self, front):
        delta = self.sums - self.count*features(front)
        # Upper bound: (3*256*255)**2 * 768 < 2**45.
        return [int(v) for v in (delta*delta).sum((1,2,3), dtype=np.int64)]

    def swap(self, front):
        normal, exchanged = self.distances(front)
        return exchanged < normal


def route(goal, swapped):
    if type(swapped) is not bool or goal not in ('ap','ar'):
        raise ValueError('unknown instruction or choice')
    return ('ar' if goal == 'ap' else 'ap') if swapped else goal
