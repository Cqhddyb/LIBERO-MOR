"""Bind the original verified Atlas starts to an independent, pinned policy profile."""
from functools import lru_cache
import math
import sys

import gate174 as gate
from gate174 import HERE, base, encode, need, save, sha
from gate121 import admission, bank, read
from layer121 import reference, REFERENCE
import vla_diag_atlas_components as components

PROFILE = '3ce297e5fccde82b14ff6a3d508766228cca0900c890ac7a31d50c1cfdc79667'
SHARDS = 8


def schedule():
    profile = read(HERE/'profile.json')
    need(sha(encode(profile))==PROFILE and encode(profile)==encode(gate.report(profile['rows'])),
         'wrong synthetic profile')
    identity = gate.identity()
    parent,proof = reference()
    need(identity['reset_seed']==parent['identity']['reset_seed'] and identity['policy']!=parent['identity']['policy'],
         'unmatched seed or reissued policy')
    starts, witnesses = [], []
    for k in proof['pairs']:
        job = parent['jobs'][2*k]
        scene,i = job['scene'],job['init']
        pair = proof['rows'][k]
        need(not admission.reasons(bank.SCENES[scene],i,pair),'unverified start')
        cpu = pair['cpu'][0]
        starts.append(dict(scene=scene,init=i,trace=cpu['trace'],handover=cpu['end'],rgb=pair['gpu'][0]['rgb'],
                           profiles=dict.fromkeys(bank.ASSIGNMENTS,PROFILE)))
        witnesses.append(pair)
    need(len(starts)==89 and len(proof['rejected'])==1,'wrong admission count')
    return dict(schema=components.VERSION,identity=identity,horizon=gate.adapter.INTERFACE['horizon'],starts=starts),witnesses


@lru_cache(None)
def locked():
    plan,pairs = schedule()
    need(encode(read(HERE/'plan.json'))==encode(plan),'unregistered roster')
    pin = components.digest(plan)
    jobs = tuple(components.index(plan,pin).items())
    need(len(jobs)==534 and plan['horizon']==10,'incorrect request count or cadence')
    return plan,jobs,pairs,pin


def slots(shard):
    need(type(shard) is int and -1<=shard<SHARDS,'unknown shard')
    starts = [0] if shard==-1 else range(shard+1,89,SHARDS)
    return [6*k+j for k in starts for j in range(6)]


def branch(i):
    need(type(i) is int and 0<=i<534,'unexpected slot')
    plan,jobs,pairs,pin = locked()
    key,(trial,budget,proof) = jobs[i]
    pair = pairs[i//6]
    need(trial.goal==bank.ASSIGNMENTS[i%6] and pair['start_id']==trial.scene.start(trial.init)['start_id'] and
         (proof['trace'],proof['handover'],proof['rgb'],proof['profile'])==
         (pair['cpu'][0]['trace'],pair['cpu'][0]['end'],pair['gpu'][0]['rgb'],PROFILE) and
         trial.key(budget=budget,**plan['identity'])==key,'wrong start, budget or key')
    return trial,budget,proof,pair,key


def ticket(i):
    trial,budget,proof,pair,key = branch(i)
    return dict(slot=i,key=key,roster=locked()[3],profile=PROFILE,admission=REFERENCE,witness=sha(encode(pair)))


def check(i,doc):
    need(set(doc)=={'ticket','exclusive_at_end','result'} and doc['exclusive_at_end'] is True and
         encode(doc['ticket'])==encode(ticket(i)),'incorrect ticket or shared device')
    trial,budget,proof,_,key = branch(i)
    row = doc['result']
    online = row['online']
    need(row['key']==key and set(online)=={'clock','query_ticks','changed_queries','changed_frames','worker_ms_p50_p95'},
         'misbound result or invalid clock fields')
    a,b = online['worker_ms_p50_p95']
    need(all(type(v) is float and math.isfinite(v) for v in (a,b)) and 0<a<=b,'invalid worker latency')
    return components.validate(trial,budget,proof,row,locked()[0])


if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        save(HERE/'plan.json',schedule()[0])
    plan,jobs,_,pin = locked()
    print('PLAN',pin,'REQUESTS',len(jobs),'TICKS',sum(j[1][1] for j in jobs))
