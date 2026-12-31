"""A data-only reference worker: one role, one fit file, no simulator, no callbacks."""
from hashlib import sha256
from pathlib import Path
import sys
import numpy as np

SHARED = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SHARED/'codex-333-rua-open-control'), str(SHARED/'codex-339-rua-visual-handover')]
from open_worker333 import require, serve
from vision339 import features, route


class Policy:
    def __init__(self, role, path, digest):
        require(role in ('upper','skill') and sha256(path.read_bytes()).hexdigest()==digest, 'wrong worker fit')
        self.upper = role=='upper'
        with np.load(path,allow_pickle=False) as params:
            expected = {'basis','ap','ar','ap_grip','ar_grip','ap_sign','ar_sign'}
            require(set(params)==(expected|{'centers'} if self.upper else expected), 'role mismatch')
            self.weights = dict(params)
        self.tick, self.direct = 0, False

    def __call__(self, obs):
        t, p = self.tick,self.weights
        require(t<280 and obs.text in ('put the butter on the plate','put the butter in the basket'), 'command')
        if t==0:
            self.text = obs.text
            swap = False
            if self.upper:
                delta = p['centers']-3*features(obs.front)
                normal, switched = (delta*delta).sum((1,2,3),dtype=np.int64)
                swap = bool(switched<normal)
            self.goal = route('ap' if self.text.endswith('plate') else 'ar',swap)
        require(obs.text==self.text, 'changed instruction')
        k,j = divmod(t,20)
        block = np.empty((10,7))
        block[:,:6] = p['basis'][j:j+10]@p[self.goal][k]
        block[:,6] = p[self.goal+'_grip'][k]
        if 140<=t<=200:
            y = float(obs.arrays()[2][1])
            if t==140:
                self.origin = y
            dy = y-self.origin
            if dy*int(p[self.goal+'_sign'].item()) < -.005:
                block[:,1] -= 4.*dy
                self.direct = True
        self.tick += 10
        action = block.clip(-1,1).astype('<f4')
        return (not self.direct,action) if self.upper else action


if __name__=='__main__':
    role, weights, checksum = sys.argv[1:]
    worker = Policy(role,Path(weights),checksum)
    serve(role,worker)
    require(worker.tick==280, 'incomplete session')
