"""Validate locally retained NPZ data before publishing the corresponding events."""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np


def digest(a):
    return hashlib.sha256(a.tobytes()).hexdigest()


def check(root):
    count = 0
    for path in sorted(root.glob('*.json')):
        record = json.loads(path.read_bytes())
        with np.load(path.with_suffix('.npz'), allow_pickle=False) as archive:
            assert archive.files == [r['cell'] for r in record['rows']] and len(archive.files) == 4
            for r in record['rows']:
                a = archive[r['cell']]
                assert a.dtype == np.float64 and np.isfinite(a).all() and np.abs(a).max() <= 1.000001
                assert a.shape == (280 if r['cut'] == 36 else 365, 7)
                for step, point in r['checkpoints'].items():
                    assert digest(a[:int(step)]) == point['prefix']
                if r['cut'] == 130:
                    assert not a[110:130, :6].any()
                    assert np.all(a[110:130, 6] == (1 if r['branch'] == 'hold' else -1))
                suffix = a[r['cut']:]
                if record['name'] != 'oracle':
                    suffix = suffix.astype(np.float32)
                assert digest(suffix) == r['actions']
                count += 1
    assert count == {'dev': 28, 'diagnostic': 336}[root.name], count
    print(root.name, count, 'verified')


if __name__ == '__main__':
    for arg in sys.argv[1:]:
        check(Path(arg))
