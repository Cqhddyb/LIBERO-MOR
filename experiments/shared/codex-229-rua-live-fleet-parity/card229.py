"""Verify the two published split ledgers, with clock and execution denominators kept apart."""
from __future__ import annotations

import argparse
import json
from statistics import median

from independent229 import audit
from plan229 import HERE, fleet, locked, need

RECEIPTS = {'pilot':'23dd1a42d5a6aea93f0a471eddc233ba9eb4f50182ba7ac78066e8a595d66208',
            'transfer':'a3edc2809c521f2e66b175c7ea38321aaddd0ce41112f6f05576324c4728a380'}


def clocks(waves,mode):
    samples = [row['ns'] for w in waves for row in w[mode]]
    spans = {'pre_submit':('waiting','submitted'), 'submit_to_dispatch':('submitted','sent'),
             'dispatch_to_resume':('sent','resumed'), 'total':('waiting','resumed'), 'wall':('start','finish')}
    data = {name:[n[b]-n[a] for n in samples] for name,(a,b) in spans.items()}
    need(all(a+b+c == d for a,b,c,d in zip(*list(data.values())[:4],strict=True)), 'overlap')
    return {k:dict(sum_ns=sum(v),median_ns=median(v),max_ns=max(v)) for k,v in data.items()}


def verify(part):
    plan = locked(part)
    doc = fleet.read(HERE / ('pilot.json' if part == 'pilot' else 'transfer.json.gz'))
    need(fleet.pin(doc) == RECEIPTS[part], 'published receipt changed')
    result = fleet.score(plan,doc)
    other = audit(part,doc)
    n = result['paired']
    need(other['episodes'] == n*2 == len(result['windows'])*8 and other['ticks'] == n*560 and
         other['reverse_batches'] == len(result['windows']) and other['digest'] == fleet.pin(doc), 'split mismatch')
    for field, label in [('camera_reads','reads'),('captures','captures'),('returns','returns'),
                         ('direct_ticks','direct_ticks'),('cross','wrong_slot'),('spent','spent'),('prior','stale')]:
        need(sum(x[field] for x in result['modes'].values()) == other[label], 'independent check differs')
    for mode,record in result['modes'].items():
        record['clock'] = clocks(doc['waves'],mode)
        record['sim_seconds'] = n*14
        need(record['clock']['total']['sum_ns'] == record['waiting_ns'] and
             record['clock']['wall']['sum_ns'] == record['elapsed_ns'] and
             record['returns']*20 + record['direct_ticks'] == 280*n, 'clock or control mismatch')
    return dict(split=part, **other, **result)


def display(c):
    print('229 |', c['split'], '| serial/four-process matches', c['paired'], '| reversed waves', c['reverse_batches'],
          '| confirmed hand-backs', c['returns'], '| physical ticks', c['ticks'], '| opening fixture, no model score')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('part',choices=RECEIPTS)
    ap.add_argument('--json',action='store_true')
    args = ap.parse_args()
    card = verify(args.part)
    if args.json:
        print(json.dumps(card,sort_keys=True))
    else:
        display(card)
