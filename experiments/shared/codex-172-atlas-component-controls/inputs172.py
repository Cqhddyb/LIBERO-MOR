"""Rebuild a pinned six-request roster from 121; join original and new rows only by trial identity."""
from __future__ import annotations

import gzip
import json
import sys

from plan172 import COVERAGE, INDEX, RESPONSE, bank, encode, locked, need, read, reference, sha
import vla_diag_atlas_components as components
sys.path.insert(0,str(INDEX))
import coverage140 as census


PANEL = 'e201eda6ade8187a27f990dac1b5e65c1db16438be81b0c9623e4032cac7b5b2'
EXAMPLE = 'f80b1dbe2ba6a8bbe232f2fe86319e7ae02befd145489cab32df86e6e2920028'


def single_rows():
    """031 and 110 overlap in four requests. Their bytes must agree."""
    single = census.single
    plan,proof = single.dispatch()
    archived = census.old.read('native_table')
    by_key = {r['key']:r for r in archived['rows'] if r['condition']=='clean'}
    need(len(by_key)==20,'original singles missing')
    rows = single.inherited(plan,proof)
    for layer,pin in census.old.read('card')['layer_digests'].items():
        raw = gzip.decompress((single.HERE/(layer+'.json.gz')).read_bytes())
        doc = json.loads(raw)
        need(raw==encode(doc)+b'\n' and sha(encode(doc))==pin,'historical response layer changed')
        batch = single.validated(plan,proof,layer,doc)
        need(rows.keys().isdisjoint(batch),'duplicate historical layer')
        rows.update(batch)
    need(set(rows)==set(range(80)),'historical singles missing')
    for i,row in rows.items():
        job = plan['jobs'][i]
        need(row['key']==job['key'] and (row['key'] in by_key)==job['reuse'] and
             encode(by_key.setdefault(row['key'],row))==encode(row),'historical overlap drift')
    need(len(by_key)==96,'unrecognised historical single')
    return by_key


def dual_rows():
    dual = census.dual
    bindings = read(dual.HERE/'card.json',census.COMPLETE)['bindings']
    result = {}
    for shard,pin in bindings.items():
        path = dual.HERE/('pilot.json' if shard=='-1' else f'shard{shard}.json.gz')
        docs = read(path) if shard=='-1' else json.loads(gzip.decompress(path.read_bytes()))
        need(sha(encode(docs))==pin,'historical dual changed')
        for doc in docs:
            row = doc['result']
            need(row['key'] not in result and doc['profile']==RESPONSE and doc['exclusive_at_end'] is True,
                 'dual layer or exclusivity drift')
            result[row['key']] = row
    need(len(result)==178,'historical dual missing')
    return result


def roster():
    old = census.check()
    need(sha(encode(old)+b'\n')==COVERAGE,'unrecognized 140 census')
    parent,proof = reference()
    plan = locked()[0]
    need((plan['budget'],parent['budget'])==(components.SINGLE,components.DUAL) and
         parent['identity']==plan['identity'] and parent['horizon']==plan['horizon'],'historical policy changed')
    singles = census.controls(plan['identity'])
    starts = []
    for pair in proof['pairs']:
        job = parent['jobs'][pair*2]
        scene,i = job['scene'],job['init']
        witness = census.start(proof['rows'][pair],RESPONSE)
        profiles = {g:RESPONSE for g in bank.ASSIGNMENTS}
        for atom in components.ATOMS:
            key = scene,i,atom
            need((key in singles)==(pair in plan['reused_pairs']),'unexpected historical overlap')
            if key in singles:
                match = census.match(singles,scene,i,atom,witness)
                need(all(match[:4]),'unmatched historical control')
                profiles[atom] = singles[key]['profile']
        starts.append(dict(scene=scene,init=i,trace=witness['reset'][0],handover=witness['reset'][1],
                           rgb=witness['rgb'],profiles=profiles))
    spec = dict(schema=components.VERSION,identity=plan['identity'],horizon=plan['horizon'],starts=starts)
    return spec,old,set(singles)


def inputs(docs):
    spec,old,prior = roster()
    pin = components.digest(spec)
    need(pin==PANEL,'derived component plan changed')
    tasks = components.index(spec,pin)
    existing = single_rows()
    dual = dual_rows()
    new = {doc['result']['key']:doc['result'] for doc in docs.values()}
    pending = {j['key'] for j in locked()[0]['jobs']}-new.keys()
    need(len(tasks)==534 and len(new)==len(docs) and len(tasks.keys() & existing.keys())==40 and
         existing.keys().isdisjoint(new) and dual.keys().isdisjoint(existing.keys()|new.keys()) and
         len(new)+len(pending)==316 and set(tasks)==((tasks.keys() & existing.keys())|dual.keys()|new.keys()|pending),
         'incorrect partition of six-request roster')
    # Per-source gates verified actual handover, cameras and response; identify the bound receipt by its trial key.
    records = existing | dual | new
    rows = [dict(proof=proof,result=records[key]) for key,(_,_,proof) in tasks.items() if key in records]
    return spec,dict(plan_sha256=pin,rows=rows),old,prior


def example():
    """Small complete fixture: the first pair in 121 and the four pilot controls in 172."""
    from receipts172 import HERE, partition
    from copy import deepcopy
    docs = partition(-1,read(HERE/'pilot.json'))
    plan,proof = reference()
    starts = census.dual.partition(plan,proof,-1,read(census.dual.HERE/'pilot.json'))
    first = plan['jobs'][0]
    witness = census.start(proof['rows'][0],RESPONSE)
    spec = dict(schema=components.VERSION,identity=deepcopy(plan['identity']),horizon=plan['horizon'],
                starts=[dict(scene=first['scene'],init=first['init'],trace=witness['reset'][0],
                            handover=witness['reset'][1],rgb=witness['rgb'],profiles=dict.fromkeys(bank.ASSIGNMENTS,RESPONSE))])
    pin = components.digest(spec)
    tasks = components.index(spec,pin)
    need(pin==EXAMPLE,'example plan changed')
    records = [d['result'] for d in [*docs.values(),*starts.values()]]
    rows = [dict(proof=deepcopy(tasks[r['key']][2]),result=r) for r in records]
    return spec,dict(plan_sha256=pin,rows=rows)
