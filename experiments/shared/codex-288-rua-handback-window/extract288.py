"""On the registered archive host: open exactly the requested .npy files, emit commitments only."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys


def require(value):
    if not value:
        raise ValueError('unverified action tape')


def extract(root,batch):
    require(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and root.resolve(strict=True)==root and len(batch)==600)
    import numpy as np
    rows = []
    for i,r in enumerate(batch):
        require(r['index']==i and set(r)=={'key','receipt','index','commands'} and re.fullmatch('[0-9a-f]{64}',r['key']))
        folder = root/r['key']
        src = folder/'actions.npy'
        receipt = folder/'receipt.json'
        require(src.resolve(strict=True)==src and receipt.resolve(strict=True)==receipt)
        doc = json.loads(receipt.read_bytes())
        require(doc['ticket']['index']==i and doc['ticket']['key']==r['key'] and
                doc['replay']==r['receipt']==sha256(json.dumps(doc['physical'],sort_keys=True,separators=(',',':'),
                                                              allow_nan=False).encode()).hexdigest())
        tape = np.load(src,allow_pickle=False)
        require(tape.shape==(560,7) and tape.dtype==np.dtype('<f4') and np.isfinite(tape).all() and
                np.max(abs(tape))<=1 and sha256(tape.tobytes()).hexdigest()==r['commands']==doc['physical']['commands'])
        rows.append(dict(r,prefix=sha256(tape[:280].tobytes()).hexdigest()))
    return rows


if __name__=='__main__':
    print(json.dumps(extract(Path(sys.argv[1]),json.load(sys.stdin)),sort_keys=True,separators=(',',':')))
