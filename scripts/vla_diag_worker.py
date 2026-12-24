"""One trusted adapter in its own Python environment. No evaluator or simulator imports."""

import hashlib
import importlib.util
import json
import sys
import time
from pathlib import Path

import numpy as np


def main(adapter):
    # Keep ordinary model logging off the reply stream.
    stream, sys.stdout = sys.stdout.buffer, sys.stderr

    def send(msg):
        if {'libero', 'mujoco', 'robosuite'}.intersection(sys.modules):
            raise RuntimeError('Adapter imported simulator code')
        stream.write(json.dumps(msg, allow_nan=False).encode() + b'\n')
        stream.flush()

    spec = importlib.util.spec_from_file_location('user_policy', adapter)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    sys.path.insert(0, str(adapter.parent))
    spec.loader.exec_module(module)
    policy = module.Policy()
    send({'interface': module.INTERFACE, 'file_sha256': hashlib.sha256(adapter.read_bytes()).hexdigest()})
    for line in sys.stdin.buffer:
        request = json.loads(line)
        if request['op'] == 'reset':
            policy.reset()
            send({'reset': True})
            continue
        if request['op'] != 'predict':
            raise ValueError('Unknown request')
        obs = {
            k: v if isinstance(v, str) else np.asarray(v, dtype=np.float32)
            for k, v in request['state'].items()
        }
        for name in request['views']:
            buf = sys.stdin.buffer.read(256 * 256 * 3)
            obs[name] = np.frombuffer(buf, np.uint8).reshape(256, 256, 3).copy()
        start = time.perf_counter_ns()
        actions = np.asarray(policy.predict(obs))
        if actions.dtype.kind not in 'fiu' or actions.shape != (module.INTERFACE['horizon'], 7):
            send({'error': 'Expected a numeric (horizon, 7) array'})
            return
        if not np.isfinite(actions).all() or (actions < -1).any() or (actions > 1).any():
            send({'error': 'Action outside [-1,1] or nonfinite'})
            return
        send({'chunk': actions.tolist(), 'ms': (time.perf_counter_ns() - start) / 1e6})


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve(strict=True))
