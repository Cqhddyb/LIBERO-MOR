"""Check archived privileged actions and each policy suffix before publication."""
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
            for row in record['rows']:
                a = archive[row['cell']]
                assert np.isfinite(a).all() and np.abs(a).max() <= 1.000001
                if row['cut']:
                    assert a.dtype == np.float32 and a.shape == (280-row['cut'], 7)
                    assert digest(a) == row['actions']
                else:
                    assert a.shape == (235, 7)
                    for t in (110, 165):
                        assert digest(a[:t]) == row['checkpoints'][str(t)]['prefix']
                count += 1
    assert count == {'dev': 20, 'diagnostic': 240}[root.name]
    print(root.name, count, 'verified')


if __name__ == '__main__':
    for arg in sys.argv[1:]:
        check(Path(arg))
