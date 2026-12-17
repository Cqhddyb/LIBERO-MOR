"""Optional verification of local action archives, separate from the public event audit."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


def check(root):
    files = sorted(root.glob('*.json'))
    assert files and {p.stem for p in files} == {p.stem for p in root.glob('*.npz')}
    for path in files:
        rows = json.loads(path.read_bytes())['rows']
        with np.load(path.with_suffix('.npz'), allow_pickle=False) as archive:
            assert len(rows) == 4 and archive.files == [r['cell'] for r in rows]
            for row in rows:
                a = archive[row['cell']]
                assert a.shape == (280, 7) and a.dtype == np.float32
                assert np.isfinite(a).all() and np.abs(a).max() <= 1.000001
                assert a[0].tolist() == row['first_action']
                for key, value in [('actions_hash', a), ('chunk_hash', a[:row['block']])]:
                    assert hashlib.sha256(value.tobytes()).hexdigest() == row[key], (path.name, row['cell'], key)
    print(root.name, len(files), 'archives,', 4 * len(files), 'trajectories verified')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path, nargs='+')
    for folder in parser.parse_args().root:
        check(folder)
