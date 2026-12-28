"""Recount two uninterrupted skill segments. Require both orders; do not fill missing branches."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import plan194 as p
from plan194 import HERE, branch, encode, host, need, read, save, sha
from check194 import matched

PLAN = 'b04cd380875bca87d5c8704604db6c5b3d73b0225d82c2845e52c17d4e1c186d'
PILOT = '8307590a31c9940ee3f8d77e333fe6e22e2a7c29f40b2cad797a3528b8b788cd'
ORDERS = ('sentence','reverse')


def load():
    parts = {-1:read(HERE/'pilot.json')}
    allowed = {HERE/f'shard{s}.json.gz':s for s in range(4)}
    need(set(HERE.glob('shard*.json.gz'))<=set(allowed),'unknown shard')
    for path,s in allowed.items():
        if path.exists():
            raw = gzip.decompress(path.read_bytes())
            parts[s] = json.loads(raw)
            need(raw==encode(parts[s])+b'\n','unexpected bytes')
    return parts


def four(data,labels):
    out = dict.fromkeys(labels,0)
    for left,right in data:
        need(type(left) is type(right) is bool,'unobserved condition')
        out[labels[0 if left and right else 1 if left else 2 if right else 3]] += 1
    return out


def arm_summary(samples):
    rows = [x for x,_ in samples]
    at_return = [x for x in rows if x['first_local']]
    lost = sum(x['first_lost'] for x in rows)
    retained = sum(x['first_final'] for x in at_return)
    need(lost+retained==len(at_return),'first placement opportunity drift')
    labels = ('both','only_first','only_second','neither')
    def joint(values):
        return four(((x['first_final'],x['second_final']) for x in values),labels)
    totals = {k:sum(x[k] for x in rows) for k in rows[0]}
    grants = {k:sum(d['wire'][k] for _,d in samples) for k in ('returned','actionable','ticks','elapsed_ns')}
    grants['queries'] = sum(len(d['wire']['queries']) for _,d in samples)
    # Fixed order on all supported Python versions, including 3.12+.
    clock = dict.fromkeys(('wall_s','blocked_s','sim_s'),0.)
    for _,d in samples:
        for k in clock:
            clock[k] += d['clock']['full'][k]
    return dict(n=len(rows),counts=totals,eligible=len(at_return),retained=retained,lost=lost,
                at_end=joint(rows),at_end_given_first_local=joint(at_return),grants=grants,clock=clock)


def collect(parts):
    spec,pin = p.locked()
    need(pin==PLAN and -1 in parts and sha(encode(parts[-1]))==PILOT,'unbound references or pilot')
    rows = {}
    for s,ds in parts.items():
        for i,d in zip(p.slots(s),ds,strict=True):
            need(i not in rows and encode(d['ticket'])==encode(branch(i)[3]),'unexpected ticket')
            rows[i] = d
    groups = {}
    for i in sorted(rows):
        if not i%2:
            groups[i//2] = matched(i//2,[rows[i],rows[i+1]])
    missing = sorted(set(range(22))-rows.keys())
    doc = dict(schema='rua-ordered-skill-controls-v1',roster=pin,starts=spec['starts'],expected_pairs=11,
               verified_pairs=len(groups),pending=missing,bindings={str(s):sha(encode(r)) for s,r in parts.items()},
               scores=None)
    if missing:
        return doc
    need(len(groups)==11 and all(v['prefix_match'] for pair in groups.values() for v in pair.values()),
         'do not pool unverified prefixes')
    buckets = {name:[] for name in (*ORDERS,'all')}
    native = []
    for j,case in enumerate(spec['cases']):
        r = p.population(case['panel'])[case['slot']]
        need(case['baseline']==r['replay'],'changed joint reference')
        native.append(r['physical']['process']['terminal']['strict'])
        for i in (2*j,2*j+1):
            name = ORDERS[int(spec['arms'][i]['reverse'])]
            item = (groups[j][name],rows[i])
            buckets[name].append(item)
            buckets['all'].append(item)
    orders = {k:four(((g['sentence'][k],g['reverse'][k]) for g in groups.values()),
                    ('both','sentence_only','reverse_only','neither'))
              for k in ('strict','tolerant','first_pass','both_final','first_lost','second_final')}
    doc['scores'] = dict(native_joint_strict=sum(native),cases=len(native),arms={k:arm_summary(v) for k,v in buckets.items()},
                         by_case={str(i):g for i,g in groups.items()},paired=orders)
    return doc


def check(write=False):
    doc = collect(load())
    f = HERE/'card.json'
    if doc['pending']:
        need(not write and not f.exists(),'cannot publish incomplete results')
    else:
        if write:
            save(f,doc)
        need(encode(doc)==encode(read(f)),'outcome drift')
    return doc


def display(doc):
    print('194 | measured orders, not autonomous planning | verified pairs',doc['verified_pairs'],'of',doc['expected_pairs'])
    if doc['pending']:
        print('No aggregate while trials are missing.')
        return
    v = doc['scores']
    print('native joint strict',v['native_joint_strict'],'of',v['cases'],'| matched strict',v['paired']['strict'])
    for k in (*ORDERS,'all'):
        x = v['arms'][k]
        print(k,'| strict',x['counts']['strict'],'of',x['n'],'| retained at end',x['retained'],'of',x['eligible'],
              '| local outcomes',x['at_end'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write',action='store_true')
    result = check(**vars(parser.parse_args()))
    print(sha(encode(result)))
    display(result)
