"""Bind complementary TBD trials to both admission layers and to a unique physical request slot."""
from __future__ import annotations

from functools import lru_cache
import gzip
import json
import math
import sys

import gate177 as gate
from gate177 import HERE, GOALS, admission, bank, base, encode, need, read, save, sha
import vla_diag_atlas_components as components

CPU = 'def4bf2c8384864114c4050a69a3ba53e873ce10cec89effe16657c51c6f9984'
EGL = '87b82e32c861f9067936948d2a4566791f624744a4391ea6e04f41710ad31d7b'
RESPONSE = gate.previous.RESPONSE
SHARDS = 8


def layer(name,pin,cpu=None):
    raw = gzip.decompress((HERE/(name+'.json.gz')).read_bytes())
    doc = json.loads(raw)
    need(raw==encode(doc)+b'\n' and sha(encode(doc))==pin and
         encode(gate.report(doc['rows'],cpu))==encode(doc) and
         encode(doc['rows'][0])==encode(read(HERE/(name+'_pilot.json'))),'wrong handover evidence')
    return doc


def schedule():
    original,roster = gate.locked()
    cpu = layer('cpu',CPU)['rows']
    egl = layer('egl',EGL,cpu)
    pairs = {}
    jobs = []
    loads = [0]*SHARDS
    for k in egl['passed']:
        j = original['jobs'][k]
        pair = dict(start_id=j['start'],cpu=cpu[k],gpu=egl['rows'][k])
        need(not admission.reasons(bank.SCENES[j['scene']],j['init'],pair),'unapproved start')
        pairs[k] = pair
        # Assign a complete group, not isolated arms, and never dispatch reused keys.
        if not jobs:
            need(not j['reuse'],'pilot needs all six')
            shard = -1
        else:
            shard = min(range(SHARDS),key=loads.__getitem__)
        for g,key in j['keys'].items():
            if g in j['reuse']:
                continue
            budget = 560 if g in GOALS else 280
            if shard>=0:
                loads[shard] += budget
            jobs.append(dict(slot=len(jobs),pair=k,scene=j['scene'],init=j['init'],goal=g,key=key,
                             proof=sha(encode(pair)),budget=budget,shard=shard))
    need(len({j['key'] for j in jobs})==len(jobs)==sum(6-len(original['jobs'][k]['reuse']) for k in pairs)
         and all(loads) and original['horizon']==12,'unexpected roster or cadence')
    return dict(schema='atlas-complement-attempts-177-v1',roster=roster,cpu=CPU,egl=EGL,profile=RESPONSE,
                identity=original['identity'],horizon=12,admitted=egl['passed'],rejected=egl['rejected'],
                budgets=loads,jobs=jobs),pairs


@lru_cache(None)
def locked():
    plan,pairs = schedule()
    need(encode(read(HERE/'execution.json'))==encode(plan),'unregistered execution')
    return plan,pairs,sha(encode(plan))


def slots(shard):
    need(type(shard) is int and -1<=shard<SHARDS,'invalid partition')
    return [j['slot'] for j in locked()[0]['jobs'] if j['shard']==shard]


def branch(i):
    plan,pairs,_ = locked()
    need(type(i) is int and 0<=i<len(plan['jobs']),'unknown slot')
    j = plan['jobs'][i]
    t = base.sim.Trial(j['scene'],j['init'],j['goal'])
    pair = pairs[j['pair']]
    need(sha(encode(pair))==j['proof'] and pair['start_id']==t.scene.start(t.init)['start_id'] and
         t.key(budget=j['budget'],**plan['identity'])==j['key'] and i==j['slot'],'misbound request')
    return t,j,pair


def ticket(i):
    j = branch(i)[1]
    return dict(slot=i,roster=locked()[2],key=j['key'],profile=RESPONSE,proof=j['proof'])


def evidence(pair,profile):
    a,b = pair['cpu'][0],pair['gpu'][0]
    return dict(trace=a['trace'],handover=a['end'],rgb=b['rgb'],profile=profile)


def check(i,doc):
    t,j,pair = branch(i)
    need(set(doc)=={'ticket','result','exclusive_at_end'} and doc['exclusive_at_end'] is True and
         encode(doc['ticket'])==encode(ticket(i)),'not an admitted exclusive attempt')
    row = doc['result']
    online = row['online']
    a,b = online['worker_ms_p50_p95']
    need(row['key']==j['key'] and set(online)=={'clock','query_ticks','changed_queries','changed_frames','worker_ms_p50_p95'}
         and type(a) is type(b) is float and 0<a<=b and math.isfinite(b),'worker report mismatch')
    return components.validate(t,j['budget'],evidence(pair,RESPONSE),row,locked()[0])


if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        save(HERE/'execution.json',schedule()[0])
    doc,_,pin = locked()
    print('plan',pin,'requests',len(doc['jobs']),'shard sizes',[len(slots(k)) for k in range(-1,SHARDS)])
    print('first group',doc['jobs'][0]['scene'],'ticks',sum(j['budget'] for j in doc['jobs']),
          'calls',sum(math.ceil(j['budget']/12) for j in doc['jobs']))
