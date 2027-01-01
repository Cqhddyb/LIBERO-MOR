"""Trusted lookup only, run by the pair worker in a fresh directory with private answers."""
import hashlib
import json
from pathlib import Path

import numpy as np
import vla_diag_rua_native_codec as codec


class Policy:
    def reset(self):
        path = Path(__file__)
        self.route = path.stem
        self.rows = json.loads((path.parent/'motor.json').read_bytes())
        self.used = set()

    def predict(self, obs):
        native = codec.convert(obs,source=codec.RUA,target=codec.NATIVE)
        # Recompute the model-facing identity from the worker's decoded input. No ordinal is sent.
        text = native['instruction'].encode('utf8')
        h = hashlib.sha256(len(text).to_bytes(4,'little')+text)
        for k in codec.VIEWS:
            h.update(native[k].tobytes())
        for k in codec.STATE:
            h.update(native[k].astype('<f4',copy=False).tobytes())
        key = h.hexdigest()
        if key in self.used or key not in self.rows:
            raise ValueError('unexpected or repeated native input')
        self.used.add(key)
        index,chunk = self.rows[key]
        if self.route=='delegate' or (self.route=='alternate' and index%2==0):
            return None
        if self.route not in ('direct','alternate','skill'):
            raise ValueError('unknown schedule')
        return codec.actions(np.array(chunk,dtype=np.float32),horizon=len(chunk))
