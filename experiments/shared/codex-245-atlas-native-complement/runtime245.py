"""Binding and evidence checks for the two new native panels. No dispatch."""
from functools import lru_cache
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/'codex-222-atlas-pack-policies'),str(HERE.parent/'codex-226-atlas-two-bin-witness')]
import run222 as native
from run222 import STEPS, POLICIES, encode, need, read, save, sha, scoring, metrics, sim
import run226 as control
import vla_diag_atlas_receiver_events as judge

PLAN = 'ebf728d7b3e16e53f80accfc3baf739f2aa0150e82849cdcba707c428430c821'
DEVICE = '6671380cb748a91ec002586db35bbf89da98450c7700837bee822475287d685d'
AUDIT = '8ef543ce45bef59ce6802b5d1661e9ef9d1a5d4db79880f8f1a5a00cd4345290'
PILOT = (0,1,84,85)
SHARDS = 16


def pin(d):
    return sha(encode(d))


def ids(shard):
    need(type(shard) is int and -1<=shard<SHARDS,'unknown shard')
    if shard==-1:
        return list(PILOT)
    starts = [i for i in range(0,190,2) if i not in PILOT]
    return [i+j for i in starts[shard::SHARDS] for j in (0,1)]


@lru_cache(None)
def locked():
    doc = read(HERE/'plan.json')
    old = read(native.HERE/'plan.json')
    need(pin(doc)==PLAN and pin(old)==native.PLAN and doc['profiles']==old['profiles'] and
         pin(read(HERE/'events-full.json'))==AUDIT and doc['physical_authorized'] is False and
         doc['ticks']==STEPS==560 and doc['hz']==20 and len(doc['rows'])==190,'unbound input')
    need([doc['rows'][i] for i in PILOT]==read(HERE/'pilot.json')['rows'] and
         sorted(i for s in range(-1,SHARDS) for i in ids(s))==list(range(190)),'pilot or slice drift')
    return doc


def branch(name,i):
    need(name in POLICIES and type(i) is int and 0<=i<190,'unknown row or policy')
    doc = locked()
    row = doc['rows'][i]
    reg = judge.catalog.sorting if row['layer']=='sorting' else judge.catalog.low
    scene = reg.SCENES[row['scene']]
    task,_ = scene.compile(0,row['goal'])
    rec = dict(layer=row['layer'],objects=list(scene.objects),task=task)
    judge.bind(rec)
    profile = doc['profiles'][name]
    need(row['request']==task['request_id'] and row['semantic']==task['semantic_id'] and
         row['start']==task['start_id'] and row['expected']['bddl']==task['bddl_sha256'] and
         row['expected']['seed']==task['seed'] and row['receivers']==rec['objects'][2:4] and
         row['keys'][name]==native.p.key(task,profile['identity']),'bound request changed')
    return scene,rec,dict(index=i,key=row['keys'][name],policy=name,profile=profile['profile'],roster=PLAN,
                          proof=pin(row),request=row['request'])


def verify_streams(record,streams):
    """Cross-check the independent event adapter against the historical verifier."""
    out = judge.score(record,streams)
    names,wanted,_ = judge.bind(record)
    a,f = streams['atoms'],streams['fingers']
    good = [all(a[k][t] in '13' for k in wanted) for t in range(STEPS)]
    contacts = [{k:int(v[t]) for k,v in f.items() if v[t]!='0'} for t in range(STEPS)]
    terminal = metrics.score_episode_events(good,contacts,primary_targets=names[:2],allowed_receivers=names[2:4])
    need(all(out[k] is terminal[k] for k in ('strict','strict20','followed','other_run3')) and
         out['first_strict']==terminal['strict_first'] and out['lost'] is terminal['endpoint_strict_loss'],
         'historical joint predicate or release drift')
    free = all(not set(names[:2])&set(mask) for mask in contacts[-10:])
    need(out['tolerant'] is (terminal['goal_maintained'] and free and streams['collateral']['minimal_effect']),
         'tolerant mismatch')
    if record['layer']=='sorting':
        old = control.judge.score(record['task']['scene_id'],record['task']['goal'],streams)
        need(pin(old)==pin({k:v for k,v in out.items() if k!='local'}),'sorting verdict changed')
    for j,k in enumerate(wanted):
        v = scoring.local(a[k],f[names[j]])
        need(out['local']['first'][j]==v['first'] and out['local']['last'][j] is v['end'],
             'target event mismatch')
    return out


def valid_hash(v):
    return type(v) is str and bool(re.fullmatch('[a-f0-9]{64}',v))


def check(name,i,row):
    _,record,tag = branch(name,i)
    need(set(row)=={'ticket','hardware','exclusive_at_end','physical','online','replay','inputs','chunks'} and
         pin(tag)==pin(row['ticket']) and row['hardware']==DEVICE and row['exclusive_at_end'] is True,
         'wrong request, device or device contention')
    x = row['physical']
    need(set(x)=={'commands','states','end','streams','close_segments'} and
         all(valid_hash(x[k]) for k in ('commands','states','end')) and row['replay']==pin(x),'bad physical replay')
    starts = x['close_segments']
    need(type(starts) is list and all(type(t) is int and 3<=t<=STEPS for t in starts) and
         all(b-a>=6 for a,b in zip(starts,starts[1:])),'invalid close confirmations')
    events = verify_streams(record,x['streams'])
    h = locked()['profiles'][name]['horizon']
    scoring.validate_online(row['online'],h,events['first_strict'])
    ticks = list(range(1,STEPS+1,h))
    need(pin(row['online']['query_ticks'])==pin(ticks) and type(row['inputs']) is list and
         len(row['inputs'])==len(ticks) and all(map(valid_hash,row['inputs'])),'incomplete observation accounting')
    chunks = row['chunks']
    need(set(chunks)=={'native','submitted','used'} and valid_hash(chunks['native']) and
         chunks['submitted']==x['commands'] and pin(chunks['used'])==pin([min(h,STEPS+1-t) for t in ticks]) and
         (STEPS%h!=0 or chunks['native']==x['commands']),'incorrect command prefix or charge')
    return events


def compare_inputs(rows):
    # Same policy input for the same request. Neither policy sees controller-specific metadata.
    need(set(rows)==set(POLICIES),'two complete controllers required')
    indices = None
    observations = {}
    for name,records in rows.items():
        slots = set()
        for row in records:
            i = row['ticket']['index']
            check(name,i,row)
            need(i not in slots and observations.setdefault(i,row['inputs'][0])==row['inputs'][0],
                 'repeated trial or first policy packets differ')
            slots.add(i)
        need(slots and all((i^1) in slots for i in slots) and (indices is None or slots==indices),
             'missing direction or controller')
        indices = slots
    return pin({str(i):h for i,h in observations.items()})
