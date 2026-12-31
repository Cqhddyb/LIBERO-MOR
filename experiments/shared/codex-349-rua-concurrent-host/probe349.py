"""Two diagnostic sentinels, not learned controllers. Neither sees the host condition."""
from pathlib import Path
import sys
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'codex-333-rua-open-control'))
from open_worker333 import require, serve


class Probe:
    def __init__(self, role):
        require(role in ('upper','skill'), 'unknown role')
        self.upper = role == 'upper'
        self.index = 0

    def __call__(self, obs):
        i = self.index
        self.index += 1
        require(i < 28, 'too many decisions')
        delegate = i % 4 != 1
        writes = self.upper != delegate
        actions = np.zeros((10,7), dtype='<f4')
        actions[:,6] = -1
        if writes:
            # Context-independent exercise; distinguish chunks and roles exactly.
            actions[:5,0] = (i+5)/1024
            actions[:5,1] = (-1 if self.upper else 1)/64
            actions[5:,:2] = -actions[:5,:2]
        else:
            # One byte per coordinate, including leading zeros. Never dispatched.
            actions[:8,:4] = np.frombuffer(obs.digest(),dtype=np.uint8).reshape(8,4)/8192
        return (delegate,actions) if self.upper else actions


if __name__ == '__main__':
    role, = sys.argv[1:]
    policy = Probe(role)
    serve(role, policy)
    require(policy.index==28,'missing decisions')
