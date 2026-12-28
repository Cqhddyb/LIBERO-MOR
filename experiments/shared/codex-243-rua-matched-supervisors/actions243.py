"""Rebuild and seal only 8B answers; never read new 2B answers or retry outcomes."""
import argparse
import gzip

import exam243 as exam
from exam243 import HERE, PARTS, e, need, pin, encode, read, small


def decisions():
    spec,questions,packets = exam.frozen()
    old,clocks = exam.prior()
    marker,ids,manifest = e.material()
    reuse = set(spec['reuse'])
    need(marker==spec['crossover'] and reuse==old.keys() & packets.keys() and
         all(old[k]['packet']==packets[k] for k in reuse), 'unbound history')
    rows = {k:old[k] for k in reuse}
    calls = {k:clocks[k] for k in reuse}
    receipts = {}
    for part in PARTS:
        doc,receipts[part] = exam.load(part)
        for row,call in zip(doc['rows'],doc['calls'],strict=True):
            k = row['question']
            need(k not in rows and k in questions, 'repeated or unregistered')
            rows[k],calls[k] = row,call
    need(rows.keys()==calls.keys()==packets.keys() and len(rows)==906, 'incomplete answers')
    previously = {i for i in ids if e.pairs.p.anchor(i)['prior_return'] is not None}
    extra = small.subset(manifest,ids,previously)
    need(len(ids)==126 and len(previously)==12,'different included population')
    return dict(schema='rua-243-sealed-routes-v1',plan=pin(spec),prior=spec['prior'],receipts=receipts,
                scheduled_starts=68,screened_starts=len(ids)//2,overlapping_slots=sorted(previously),
                full_score=None,new_physical_trials=0,screened=small.panel(manifest,packets,rows,calls,reuse),
                outside_prior=small.panel(extra,packets,rows,calls,reuse))


def check(write=False):
    doc = decisions()
    path = HERE/'actions.json.gz'
    data = encode(doc)+b'\n'
    if write:
        with path.open('xb') as f:
            f.write(gzip.compress(data,mtime=0))
    need(gzip.decompress(path.read_bytes())==data,'different sealed decisions')
    return doc


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--write',action='store_true')
    d = check(p.parse_args().write)
    print('8B decision ledger',pin(d))
    for label in ('screened','outside_prior'):
        section = d[label]
        print(label,section['new'],section['historical'],section['actions']['observed'])
