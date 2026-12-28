"""Count hand-back delay stages on one clock. Recount old arms, do not issue them again."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
BEFORE = HERE.parent/'codex-229-rua-live-fleet-parity'
PLAN = '9d2590db40cf27f944ce66198e25a74ab926ea6426a74dd58b144d3a86614fe1'
PINS = {'pilot':'25c4e1d4b98886d3b1a37a545caa23562f69830b98b0054ecb1d62d7bb8bbf85',
        'transfer':'317cda5c6b4cd23b087274e2899dc4c1ad9b80fb81f4457b34ba3132b520376d'}


def need(ok):
    if not ok:
        raise ValueError('identity, reference or clock mismatch')


def pin(obj):
    return sha256(json.dumps(obj,allow_nan=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def load(root,part):
    return json.loads((root/'pilot.json').read_bytes() if part=='pilot' else
                      gzip.decompress((root/'transfer.json.gz').read_bytes()))


def timing(rows,ready=False):
    edges = [('start','finish'),('waiting','resumed'),('waiting','submitted'),('submitted','sent'),('sent','resumed')]
    if ready:
        edges += [('waiting','ready'),('ready','submitted'),('submitted','returned'),('returned','sent')]
    result = {}
    for a,b in edges:
        values = [row['ns'][b]-row['ns'][a] for row in rows]
        need(all(type(x) is int and x>0 for x in values))
        result[a+'_to_'+b] = dict(total_ns=sum(values),median_ns=median(values))
    need(result['waiting_to_resumed']['total_ns']==sum(result[a+'_to_'+b]['total_ns'] for a,b in edges[2:5]))
    return result


def overlap(rows):
    clocks = [row['ns'] for row in rows]
    cutoff = max(c['waiting'] for c in clocks)
    early = [i for i,c in enumerate(clocks) if c['resumed'] < cutoff]
    active = min(c['finish'] for c in clocks) - max(c['start'] for c in clocks)
    return dict(early=early,active_overlap_ns=max(0,active))


def summarize(part,run,old,plan):
    need(pin(plan)==PLAN and run['plan']==PLAN and run['part']==part and pin(old)==plan['controls'][part])
    groups, arms = [], dict(serial=[],fleet=[],ready=[])
    prior = -1
    counts = Counter()
    for wave,prev,expected in zip(run['waves'],old['waves'],plan['parts'][part],strict=True):
        need(wave['index']==prev['index']==expected['index'] and len(wave['rows'])==4)
        for i,ep in enumerate(expected['episodes']):
            row,a,b = wave['rows'][i],prev['serial'][i],prev['fleet'][i]
            need(row['slot']==i and row['episode']==ep and ep!=a['episode'] and ep!=b['episode'])
            for k in ('trace','sensors'):
                need(pin(row[k])==pin(a[k])==pin(b[k]))
            n = row['ns']
            need(all(type(x) is int for x in n.values()) and prior < n['start'] < n['waiting'] < n['ready']
                 < n['submitted'] < n['returned'] < n['sent'] < n['resumed'] < n['finish']
                 < n['start']+plan['limit_ns'])
            need(0 < row['camera_ns'] <= n['finish']-n['resumed']+n['waiting']-n['start'])
            counts.update(dict(ticks=280, camera_ns=row['camera_ns'],reads=row['sensors']['requests'],
                               captures=row['sensors']['captures'],returns=len(row['trace']['returned']),
                               direct_ticks=row['trace']['writers'].count('D')*20))
            arms['serial'].append(a)
            arms['fleet'].append(b)
            arms['ready'].append(row)
        prior = max(row['ns']['finish'] for row in wave['rows'])
        need(not overlap(prev['fleet'])['early'])
        groups.append(dict(index=wave['index'], **overlap(wave['rows'])))
    return dict(split=part,run=pin(run),matched=len(arms['ready']),early=sum(len(g['early']) for g in groups),
                any_early=sum(bool(g['early']) for g in groups),overlap=sum(g['active_overlap_ns']>0 for g in groups),
                groups=groups, totals=dict(counts),clocks={k:timing(rows,k=='ready') for k,rows in arms.items()})


def verify(part):
    run = load(HERE,part)
    need(pin(run)==PINS[part])
    return summarize(part,run,load(BEFORE,part),json.loads((HERE/'plan.json').read_bytes()))


def display(result):
    print('230 |',result['split'],'| matched serial + reversed fleet',result['matched'],
          '| received before last peer ready',result['early'],'| waves',result['any_early'],'/',len(result['groups']),
          '| overlapping',result['overlap'],'| fixed rule, not inference speed')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('part',choices=PINS)
    parser.add_argument('--json',action='store_true')
    args = parser.parse_args()
    result = verify(args.part)
    if args.json:
        print(json.dumps(result,sort_keys=True))
    else:
        display(result)
