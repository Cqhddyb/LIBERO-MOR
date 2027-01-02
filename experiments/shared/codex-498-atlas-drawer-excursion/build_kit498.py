"""Rebuild or verify the standalone roster and controls from public, closed receipts."""
import gzip
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolated498 as iso
from panel498 import HERE, canonical, digest, locked, check, need, read, task


def rebuild():
    reports = [check(locked(), 'dev'), iso.check()]
    seals = [read(HERE/(name+'.seal.json')) for name in ('dev','isolated')]
    parts = [json.loads(gzip.decompress((HERE/(name+'.json.gz')).read_bytes())) for name in ('dev','isolated')]
    ledger, starts = [], []
    for phase, report, doc in zip(('dev','transfer'), reports, parts, strict=True):
        for item, group in zip(doc['groups'], report['groups'], strict=True):
            i = group['index']
            ledger.append(dict(index=i, phase=phase, eligible=group['eligible'], excluded=group['excluded']))
            if group['eligible']:
                units = item if phase == 'dev' else item['units']
                jobs = [task.generate(i,j)[0] for j in range(2)]
                need(all(u['screen'] == group['screen'] for u in units), 'different screens')
                starts.append(dict(index=i, screen=group['screen'], requests=jobs,
                                   controls=[u['motion']['signals'] for u in units]))
    need([g['index'] for g in ledger] == list(range(8)) and [s['index'] for s in starts] == [0,1,3,5,6,7],
         'changed qualification')
    return dict(version='atlas-drawer-pairs-v1',seals=seals,ledger=ledger,starts=starts)


if __name__ == '__main__':
    data = rebuild()
    path = HERE/'drawer_catalog.json.gz'
    buf = (canonical(data)+'\n').encode('ascii')
    if sys.argv[1:] == ['--build']:
        with path.open('xb') as f:
            f.write(gzip.compress(buf,mtime=0))
    else:
        need(not sys.argv[1:], 'unexpected option')
    need(gzip.decompress(path.read_bytes()) == buf, 'catalog differs from sources')
    print(digest(data))
