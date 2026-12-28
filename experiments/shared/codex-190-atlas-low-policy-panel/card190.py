"""Recount the registered low-workspace control panel; incomplete trials are not failures."""
from __future__ import annotations

import argparse
import gzip
import json

import plan190 as p
from plan190 import branch, check, encode, need, read, save, sha, slots
import vla_diag_atlas_low_card as card

PILOT = 'da825aa2f62c5826eab8c91b6ba6cf4c7748c7406cc5789db9a1c70bf9d3d3ff'
PLAN = 'ba80eb853ae6e9b383b5f0f753a876a894a003b333ef4dd04d50a97b35640474'


def load(folder):
    parts = {-1:read(folder/'pilot.json')}
    paths = {folder/f'shard{i}.json.gz':i for i in range(p.SHARDS)}
    need(set(folder.glob('shard*.json.gz'))<=set(paths),'unknown shard')
    for f,i in paths.items():
        if f.is_file():
            raw = gzip.decompress(f.read_bytes())
            parts[i] = json.loads(raw)
            need(raw==encode(parts[i])+b'\n','noncanonical receipt file')
    return parts


def collect(roster, plan_pin, pilot_pin, parts):
    plan,pin = roster
    need(pin==sha(encode(plan))==plan_pin and -1 in parts and sha(encode(parts[-1]))==pilot_pin,
         'wrong panel or pilot')
    records = {}
    for s,rows in parts.items():
        ids = slots(s)
        need(type(rows) is list and len(rows)==len(ids),'partial shard')
        for i,d in zip(ids,rows,strict=True):
            t,_,tag = branch(roster,i)
            flags = check(roster,i,d)
            need(i not in records and d['result']['key']==tag['key'],'duplicate or changed trial')
            records[i] = t,flags,d['result']
    pending = sorted(set(range(len(plan['keys'])))-records.keys())
    out = dict(schema='atlas-low-policy-card-v1',plan=pin,profile=plan['profile'],expected=len(plan['keys']),
               verified=len(records),missing=pending,bindings={str(s):sha(encode(v)) for s,v in parts.items()},scores=None)
    items = {t:(v,r) for _,(t,v,r) in sorted(records.items())}
    need(len(items)==len(records),'duplicate request')
    if not pending:
        first = records[0][0].scene
        out['scores'] = card.score(items,plan['horizon'],(first.a,first.b))
    return out,items


def recount(module=p, plan=PLAN, pilot=PILOT, *, write=False):
    out,items = collect(module.locked(),plan,pilot,load(module.HERE))
    f = module.HERE/'card.json'
    if out['missing']:
        need(not write and not f.exists(),'incomplete ledger')
    else:
        if write:
            save(f,out)
        need(encode(read(f))==encode(out),'summary drift')
    return out,items


def display(out):
    print('plan',out['plan'],'verified',out['verified'],'of',out['expected'])
    if out['missing']:
        print('No scores until all receipts are verified.')
        return
    print('summary',sha(encode(out)))
    for kind in ('single','dual'):
        values = out['scores'][kind]
        for label,v in [('all',values['all']),*values['cells'].items()]:
            print(kind,label,v['n'],'strict, tolerant, first pass:',
                  *[v['events'][k]['yes'] for k in ('strict','tolerant','first_pass')],v['stages'])
        print('coffee table to floor | strict',values['coffee_to_floor']['strict'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write',action='store_true')
    display(recount(**vars(parser.parse_args()))[0])
