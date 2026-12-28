"""Apply the unchanged 174 worker to the complement admitted in 177. No readmission."""
from functools import lru_cache
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/p) for p in ('codex-174-atlas-molmo-components',
                                              'codex-177-atlas-workspace-complement')]
import plan174 as reference
from plan174 import PROFILE, SHARDS, bank, components, encode, need, read, save, sha
import plan177 as source

ADMISSION = '01e20a3d977b6db4171d1096026f8776dbfda5f5e647ac1055d24772c2e59fae'
FIRST = '92dcf29312d6d6828a0e11a48ba97259ef35c170efdc1fbb639ed8beaf9a989e'


def schedule():
    first,previous,_,pin = reference.locked()
    before,pairs,roster = source.locked()
    need(pin==FIRST and roster==ADMISSION and len(pairs)==76 and len(before['rejected'])==2,
         'unrecognized admission ledger')
    need(before['identity']['policy']!=first['identity']['policy'] and
         before['identity']['reset_seed']==first['identity']['reset_seed'] and first['horizon']==10,
         'unexpected policy, reset or chunk')
    candidates = source.gate.locked()[0]['jobs']
    starts = []
    used = {s['scene'] for s in first['starts']}
    other = set()
    for k,pair in pairs.items():
        j = candidates[k]
        need(j['scene'] not in used and pair['start_id']==j['start'],'repeated graph or changed state')
        other.update(j['keys'].values())  # also the 32 pre-existing TBD receipts
        proof = source.evidence(pair,PROFILE)
        starts.append(dict(scene=j['scene'],init=j['init'],trace=proof['trace'],handover=proof['handover'],
                           rgb=proof['rgb'],profiles=dict.fromkeys(bank.ASSIGNMENTS,PROFILE)))
    plan = dict(first,starts=starts)
    jobs = components.index(plan,components.digest(plan))
    need(len(jobs)==len(other)==456 and jobs.keys().isdisjoint(other) and
         jobs.keys().isdisjoint(dict(previous)) and len(used)==89 and len(previous)==534,
         'unexpected historical overlap')
    return plan,list(pairs.values())


@lru_cache(None)
def locked():
    plan,pairs = schedule()
    need(encode(read(HERE/'plan.json'))==encode(plan),'changed roster')
    pin = components.digest(plan)
    return plan,tuple(components.index(plan,pin).items()),pairs,pin


def slots(shard):
    need(type(shard) is int and -1<=shard<SHARDS,'unknown partition')
    groups = [0] if shard==-1 else range(1+shard,76,SHARDS)
    return [6*k+j for k in groups for j in range(6)]


def branch(i):
    plan,jobs,pairs,_ = locked()
    need(type(i) is int and 0<=i<len(jobs),'unknown request')
    key,(trial,budget,proof) = jobs[i]
    pair = pairs[i//6]
    need(trial.goal==bank.ASSIGNMENTS[i%6] and trial.scene.start(trial.init)['start_id']==pair['start_id']
         and proof==source.evidence(pair,PROFILE) and trial.key(budget=budget,**plan['identity'])==key,
         'unverified cameras, state or instruction')
    return trial,budget,proof,pair,key


def ticket(i):
    _,_,_,pair,key = branch(i)
    return dict(slot=i,key=key,roster=locked()[3],profile=PROFILE,admission=ADMISSION,witness=sha(encode(pair)))


def check(i,doc):
    need(set(doc)=={'ticket','exclusive_at_end','result'} and doc['exclusive_at_end'] is True and
         encode(doc['ticket'])==encode(ticket(i)),'shared device or incorrect ticket')
    trial,budget,proof,_,key = branch(i)
    row = doc['result']
    online = row['online']
    a,b = online['worker_ms_p50_p95']
    need(row['key']==key and set(online)=={'clock','query_ticks','changed_queries','changed_frames','worker_ms_p50_p95'}
         and type(a) is type(b) is float and 0<a<=b and math.isfinite(b),'worker report mismatch')
    return components.validate(trial,budget,proof,row,locked()[0])


if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        save(HERE/'plan.json',schedule()[0])
    plan,jobs,_,pin = locked()
    print('plan',pin,'trials',len(jobs),'ticks',sum(v[1] for _,v in jobs))
    print('partitions',[len(slots(i)) for i in range(-1,8)])
