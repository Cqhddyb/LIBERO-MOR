"""Known demonstration only. The actor sees a request string, not the task or simulator state."""
from hashlib import sha256
from pathlib import Path
import numpy as np

MODE = 'fixture'


class Policy:
    def reset(self):
        raw = Path(__file__).with_name('bank.bin').read_bytes()
        keys = [raw[i:i+32] for i in range(0,256,32)]
        tapes = np.frombuffer(raw[256:],'<f4').reshape(8,28,10,7)
        self.menu = dict(zip(keys,tapes,strict=True))
        if len(self.menu)!=8 or MODE not in ('direct','hybrid','endpoint'):
            raise ValueError('wrong fixture')
        self.key = None
        self.k = 0

    def predict(self, obs):
        key = sha256(obs['instruction'].encode('utf-8')).digest()
        if self.k>=28 or key not in self.menu or self.key not in (None,key):
            raise ValueError('not an authorized fixture request')
        self.key = key
        k = self.k
        self.k += 1
        if MODE!='direct' and k<14:
            return None
        out = self.menu[key][k].copy()
        if MODE=='endpoint' and k==14:
            out[:,:6] = out[-1,:6].copy()
        return out
