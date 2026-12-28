"""Independently check state commitments, event times and final ten-tick proof, standard library only."""
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_atlas_joint_coverage as inventory

PLAN = 'f9312c5c39307589c6705551061e077829e2e6de50377373b40bd79e6a624c88'
PILOT = 'b4dc9b8f8b3fbd9f5ceee2d31892ecfbdedbe422c3184bc7414d3a0b8b7317e9'


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(obj):
    return sha256(json.dumps(obj,sort_keys=True,allow_nan=False,separators=(',',':')).encode()).hexdigest()


def independently(j, i, row):
    key = digest(['atlas-dual-pick-geometry-v1','atlas-exam-pose-v1',j['request'],j['trace'],j['end'],560])
    need(set(row)=={'ticket','trace','end','physical','replay'} and key==j['key'] and key!=j['old'] and
         row['ticket']==dict(slot=i,plan=PLAN,key=key) and (row['trace'],row['end'])==(j['trace'],j['end']),
         'unregistered replay')
    p = row['physical']
    need(digest(p)==row['replay'] and all(re.fullmatch('[0-9a-f]{64}',p[k]) for k in ('commands','states','process')),
         'corrupt physical commitment')
    need(len(p['events'])==2, 'missing object')
    for seq in p['events']:
        need(len(seq)==3,'missing event')
        ts = [281 if v is None else v for v in seq]
        need(all(v is None or type(v) is int and 3<=v<=280 for v in seq) and ts == sorted(ts),'event order')
    moved = all(seq[2] is not None for seq in p['events'])
    pairs = dict(zip(('ap','ar','bp','br'),p['window'],strict=True))
    need(all(re.fullmatch('[0-3]{10}',s) for s in pairs.values()) and type(p['contact']) is bool,'bad window')
    desired = set(j['goal'].split('-'))
    all_native = all(all(int(v)%2 for v in pairs[g]) for g in desired)
    need(p['strict'] is (all_native and not p['contact']), 'strict drift')
    supported = all(pairs[g] == '3333333333' for g in desired)
    wrong = any(int(v)%2 for g in pairs.keys()-desired for v in pairs[g])
    return bool(moved and supported and not wrong and p['strict'])


def audit():
    plan = json.loads((HERE/'plan.json').read_bytes())
    need(digest(plan)==PLAN, 'changed manifest')
    inventory_card, ledger = inventory.published('full')
    old = {r['task']['request_id']:r for r,_ in inventory.catalog.catalog()[1]}
    data = inventory.source()
    sources = {p:{r['request']:r for g in ('first','next') for r in data['panels'][p][g]['rows']}
               for p in inventory.POLICIES}
    requests = [r['request'] for r in ledger if r['group'] in ('first','next')]
    need(len(requests)==330 and requests==[r['request'] for r in plan['jobs']], 'different selection')
    for j in plan['jobs']:
        k = j['request']
        meta, witness = old[k]['task'], old[k]['evidence']
        need((j['goal'],j['bddl'],j['seed'],j['old']) ==
             (meta['goal'],meta['bddl_sha256'],meta['seed'],witness['witness']), 'wrong original')
        need(j['trace']!=witness['trace'] and j['end']!=witness['end'], 'not an original mismatch')
        for d in sources.values():
            need(all(j[f]==d[k][f] for f in ('trace','end','seed','start','bddl','semantic')) and
                 digest({f:d[k][f] for f in ('trace','end','rgb')})==j['native_input'], 'not a policy start')
    parts = [HERE / 'pilot.json'] + [HERE / f'shard{i}.json.gz' for i in range(1,5)]
    need(set(HERE.glob('shard*.json.gz')) <= set(parts), 'unknown evidence')
    seen, digests, pilot = {}, [], []
    for n, path in enumerate(parts):
        if not path.exists():
            need(n>0 and not any(p.exists() for p in parts[n:]), 'gap in the audit chain')
            break
        raw = gzip.decompress(path.read_bytes()) if n else path.read_bytes().replace(b'\r\n',b'\n')
        rows = json.loads(raw)
        need(raw==inventory.catalog.canonical(rows) and len(rows)==[8,80,80,80,82][n], 'noncanonical shard')
        digests.append(digest(rows))
        if not n:
            need(digests[0]==PILOT, 'changed pilot')
        choices = [i for i,j in enumerate(plan['jobs']) if j['start'] in plan['pilot_starts']]
        remainder = sorted(set(range(330))-set(choices))
        for i,r in zip(choices if n==0 else remainder[80*(n-1):80*n if n<4 else None],rows,strict=True):
            need(i not in seen,'duplicate slot')
            seen[i] = independently(plan['jobs'][i],i,r)
            if n==0:
                pilot.append(seen[i])
    report = dict(plan=PLAN, batches=digests, verified=len(seen), pilot_witnesses=sum(pilot), summary=None)
    if len(seen)==330:
        pairs = defaultdict(Counter)
        for i in range(0,330,2):
            n = int(seen[i]) + int(seen[i+1])
            group = old[requests[i]]['task']['arena']
            for label in (group,'total'):
                pairs[label].update(starts=1, requests=2, witnessed=n, both=int(n==2), one=int(n==1), none=int(n==0))
        low = inventory_card['by_layer']['low']['exact_witness_reset']['both']['requests']
        need(low==80 and inventory_card['exact_witness_score'] is None,'prior evidence changed')
        report['summary'] = dict(pairs=dict(pairs), exact_of_410=sum(seen.values())+low,
                                  unconfirmed=[i for i,w in seen.items() if not w])
    return report


if __name__=='__main__':
    print(json.dumps(audit(),sort_keys=True))
