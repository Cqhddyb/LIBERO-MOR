"""What survived at the same time with and without the second skill? Never pool incomplete pairs."""
import argparse
import gzip
import json

import plan196 as p
from plan196 import HERE, encode, need, previous, read, save, sha

PLAN = '76b6e6af370f8d06400c3b07ee0bd4e7882de02f7d6346001073fef4e61d15f3'
PILOT = '9f671015eebcf32039dcb2638cea1e51c057fe371c4405b420ef364746bd4370'
SIDES = ('active','hold')
LABELS = ('both','only_active','only_hold','neither')


def load():
    pieces = {-1:read(HERE/'pilot.json')}
    paths = {HERE/f'shard{s}.json.gz':s for s in range(4)}
    need(set(HERE.glob('shard*.json.gz'))<=set(paths),'unexpected hold shard')
    for path,s in paths.items():
        if path.exists():
            raw = gzip.decompress(path.read_bytes())
            rows = json.loads(raw)
            need(raw==encode(rows)+b'\n','noncanonical evidence')
            pieces[s] = rows
    return pieces


def summary(pairs):
    need(all(row['active']['first_local']==row['hold']['first_local'] for row in pairs),'eligibility mismatch')
    eligible = [row for row in pairs if row['active']['first_local']]
    def matrix(key):
        return previous.four(((row['active'][key],row['hold'][key]) for row in eligible),LABELS)
    def side(k):
        rows = [row[k] for row in pairs]
        lost = [row[k] for row in eligible if not row[k]['first_final']]
        counts = {name:sum(x[name] for x in rows) for name in rows[0]}
        return dict(counts=counts,lost=len(lost),lost_with_contact=sum(x['finger_after'] for x in lost),
                    lost_without_contact=sum(not x['finger_after'] for x in lost))
    return dict(n=len(pairs),eligible=len(eligible),retained=matrix('first_final'),
                continuous=matrix('uninterrupted'),**{k:side(k) for k in SIDES})


def collect(parts):
    jobs,pin = p.locked()
    need(pin==PLAN and -1 in parts and sha(encode(parts[-1]))==PILOT,'changed plan or first pair')
    original = previous.p.locked()[0]
    events = {}
    receipts = {row['replay'] for row in p.records().values()}
    for s,ds in parts.items():
        for i,row in zip(p.slots(s),ds,strict=True):
            need(i not in events and row['replay'] not in receipts,'reused control or trajectory')
            events[i] = p.check(i,row)
            receipts.add(row['replay'])
    doc = dict(schema='rua-direct-hold-control-v1',roster=pin,source=p.SOURCE,starts=original['starts'],
               requests=len(original['cases']),expected=len(jobs),verified=len(events),
               pending=sorted(set(range(len(jobs)))-events.keys()),scores=None,
               bindings={str(s):sha(encode(v)) for s,v in parts.items()})
    if doc['pending']:
        return doc
    grouped = {k:[] for k in (*previous.ORDERS,'all')}
    for i,arm in enumerate(original['arms']):
        group = previous.ORDERS[int(arm['reverse'])]
        grouped[group].append(events[i])
        grouped['all'].append(events[i])
    need(all(len(grouped[k])==doc['requests'] for k in previous.ORDERS),'missing order')
    doc['scores'] = dict(events={str(i):v for i,v in events.items()},**{k:summary(v) for k,v in grouped.items()})
    return doc


def check(write=False):
    doc = collect(load())
    path = HERE/'card.json'
    if doc['pending']:
        need(not write and not path.exists(),'cannot present incomplete controls as final')
    else:
        if write:
            save(path,doc)
        need(encode(doc)==encode(read(path)),'control evidence or verdict changed')
    return doc


def display(doc):
    print('196 | same-prefix physical controls, not agent trials | verified',doc['verified'],'of',doc['expected'])
    if doc['pending']:
        print('Unpaired evidence: no aggregate.')
        return
    for k in (*previous.ORDERS,'all'):
        x = doc['scores'][k]
        print(k,'| eligible',x['eligible'],'| retained',x['retained'],'| strict (active / hold)',
              *(x[side]['counts']['strict'] for side in SIDES))
    for side in SIDES:
        x = doc['scores']['all'][side]
        print(side,'| continuous',x['counts']['uninterrupted'],'| losses with / without later finger contact',
              x['lost_with_contact'],x['lost_without_contact'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write',action='store_true')
    doc = check(**vars(parser.parse_args()))
    print(sha(encode(doc)))
    display(doc)
