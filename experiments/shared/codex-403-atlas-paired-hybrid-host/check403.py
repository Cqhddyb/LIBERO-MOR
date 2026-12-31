"""Read only: verify the transport probes without importing a worker, NumPy or simulator."""
import argparse
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_pair_host as h

PINS = {
    'others': ('46387cfac814c40ff1abc6df50d4410d190858d9c1a7fba1b3017db072550ede',
               '32f8284c739b215c771c6ee8ceaa8f2dc1111d85718aa4b1cd29e01271718b8d'),
    'pilot': ('0e8287b22194b68f17f2beb919c6affdfd7333b88b0efda5e1e1a89afd4fd361',
              'ca94c868f5d7f7e5fd59e3c3d93f213551012b8e0a283f9d38b2943e1b082f32'),
}


def check(cat,phase):
    plan = h.read(HERE/(phase+'.json'))
    pin,seal = PINS[phase]
    raw = gzip.decompress((HERE/(phase+'.json.gz')).read_bytes())
    evidence = json.loads(raw)
    h.need(raw == (h.canonical(evidence)+'\n').encode('ascii'), 'non-canonical evidence')
    result = h.verify(cat,plan,pin,evidence,seal)
    t = evidence['traces']
    for i in range(0,len(t),2):
        a,b = t[i:i+2]
        h.need(all(a[k] == b[k] for k in ('screen','commands','raw','states')), 'same actions diverged')
        for left,right in zip(a['blocks'],b['blocks'],strict=True):
            h.need(left['packet'] != right['packet'], 'did not deliver different instructions')
    for trace in t:
        h.need([b['writer'] for b in trace['blocks']] == ['direct','skill']*(len(trace['blocks'])//2),
               'wrong interleaving')
    return dict(phase=phase,result=h.digest(result),transport=result['transport'],
                pairs=result['report']['pairs'],policy_score=None)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('zip',type=Path)
    args = cli.parse_args()
    cat = h.catalog(args.zip)
    print(h.canonical([check(cat,k) for k in PINS]))
