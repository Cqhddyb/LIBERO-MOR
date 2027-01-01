"""Fast independent audit of the response horizon on public 280-step signals only.

Does NOT replace effect467.py (original model/role/receipt and replay binding).
"""
from hashlib import sha256
import gzip
import json
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
LABELS = {404:'crossed-reference-parity',406:'contact-retry',413:'live-takeover',416:'translation-gain',460:'recovery-dose'}


def check(x):
    if not x:
        raise ValueError('inconsistent response time')


def pin(obj):
    return sha256(json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def source(tag,phase):
    folder = HERE.parent/f'codex-{tag}-rua-{LABELS[tag]}'
    x = json.loads(gzip.decompress((folder/(phase+'.json.gz')).read_bytes()))
    check(pin(x)==json.loads((folder/(phase+'.seal.json')).read_bytes())['evidence'])
    return x


def collect():
    report = json.loads((HERE/'results.json').read_bytes())
    check(pin(report)=='2a5585a71528f5d0f45a79f2cf179a057a857281802cfe36155a283c0207f2db')
    rows = {r['id']:r for r in report['rows']}
    check(len(rows)==len(report['rows'])==48)
    for phase in ('pilot','rest'):
        old = {k:source(k,phase) for k in LABELS}
        branches = old[406]['branches']
        live = source(460,'live-'+phase)['evidence']
        for mode,k,l,a in [('clean',old[404]['hybrid'],branches['clean_retry'],old[413]['clean']['evidence']),
                           ('stall',branches['stall_keep'],branches['stall_retry'],old[413]['stall']['evidence']),
                           ('half',old[416]['hybrid'],old[460]['L1'],live)]:
            for base,fixed,chosen in zip(*(v['ledger']['records'] for v in (k,l,a)),strict=True):
                j = base['binding']
                row = rows.pop(f"{j['pair']}:{j['side']}:{mode}")
                for actor,other in [('L',fixed),('A',chosen)]:
                    x,y = base['signals'],other['signals']
                    check(j['request']==other['binding']['request'] and len(x)==len(y)==280 and x[:160]==y[:160])
                    squared = [sum((p[b]-q[b])**2 for b in (8,9,10)) for p,q in zip(x,y)]
                    for threshold in (500,1000,2000,5000):
                        event = next((i+1 for i in range(162,280) if min(squared[i-2:i+1])>=threshold**2),None)
                        observed = row['effects'][actor]['responses_um'][str(threshold)]
                        check(observed==dict(onset=None if event is None else event-2,confirmed=event))
                        yield mode,actor,threshold,event
    check(not rows)


def table():
    values = list(collect())
    check(len(values)==48*2*4)
    print('condition contrast threshold_um confirmed/16 by_first_20 later min/median/max_ms')
    for mode in ('clean','stall','half'):
        for arm in ('L','A'):
            for threshold in (500,1000,2000,5000):
                steps = [n-160 for m,a,k,n in values if (mode,arm,threshold)==(m,a,k) and n is not None]
                span = [50*f(steps) for f in (min,median,max)] if steps else None
                print(mode,'K:'+arm,threshold,len(steps),sum(n<=20 for n in steps),sum(n>20 for n in steps),span)


if __name__=='__main__':
    table()
