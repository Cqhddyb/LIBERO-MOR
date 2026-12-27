"""Validate complete physical receipts before any component comparison or coverage count."""
import gzip
import json

from plan172 import HERE, SHARDS, branch, check, encode, locked, need, sha, slots
from vla_diag_atlas_components import events

PILOT = 'a0b427dfffd30126d99da3ce9574b3620dcb33e6b2b98d0d5299859e190ecdd5'


def partition(shard, docs):
    ids = slots(shard)
    need(type(docs) is list and len(docs)==len(ids),'incomplete partition')
    for i,doc in zip(ids,docs,strict=True):
        check(i,doc)
        events(branch(i)[0],doc['result'])
    if shard==-1:
        need(sha(encode(docs))==PILOT,'pilot changed')
    return dict(zip(ids,docs,strict=True))


def inventory(parts):
    need(-1 in parts,'missing pilot')
    docs = {}
    for shard in sorted(parts):
        rows = partition(shard,parts[shard])
        need(docs.keys().isdisjoint(rows), 'duplicate slot')
        docs.update(rows)
    plan,_,pin = locked()
    keys = [doc['result']['key'] for doc in docs.values()]
    pending = sorted(set(range(len(plan['jobs'])))-docs.keys())
    need(len(set(keys))==len(docs)==len(plan['jobs'])-len(pending), 'duplicate or unexpected request')
    return dict(roster=pin,expected=len(plan['jobs']),measured=len(docs),pending=pending,
                complete=not pending,bindings={str(k):sha(encode(v)) for k,v in parts.items()},scores=None),docs


def load(root=HERE):
    parts = {}
    for i in range(-1,SHARDS):
        path = root/('pilot.json' if i==-1 else f'shard{i}.json.gz')
        if i>=0 and not path.is_file():
            continue
        raw = path.read_bytes().replace(b'\r\n',b'\n') if i==-1 else gzip.decompress(path.read_bytes())
        rows = json.loads(raw)
        need(raw==encode(rows)+b'\n','noncanonical receipt')
        parts[i] = rows
    return inventory(parts)


if __name__=='__main__':
    status,_ = load()
    print('Verified',status['measured'],'of',status['expected'],'| bindings',status['bindings'])
    if not status['complete']:
        print('Still pending; no aggregate.')
        raise SystemExit(2)
