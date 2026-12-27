"""Make a second six-request panel without reissuing the 32 historical single goals."""
from __future__ import annotations

import gzip
import json

import plan177 as p
from plan177 import HERE, RESPONSE, bank, components, encode, need, read, sha
import inputs172 as archive
import receipts172 as historical

PILOT = '8f13da31fafc62d5ce532ee7101b89b05616d678dda7f1ca04ed3f6582dc41a8'
ROSTER = '01e20a3d977b6db4171d1096026f8776dbfda5f5e647ac1055d24772c2e59fae'
PANEL = '42a70880de2d8f2ca6151210b198103131e6fe85ffbab28290deb836e329ce60'
REFERENCE = '577e9d1bae7062eb105959bb72a3e71ee93153e0cdf1572159d64990a016c9a1'


def history(job,witness,legacy):
    profiles = dict.fromkeys(bank.ASSIGNMENTS,RESPONSE)
    for goal in bank.ASSIGNMENTS:
        key = job['scene'],job['init'],goal
        need((key in legacy)==(goal in job['reuse']),'unknown historical overlap')
        if key in legacy:
            item = legacy[key]
            need(item['reset']==(witness['trace'],witness['handover']) and item['rgb']==witness['rgb'],
                 'do not join different resets or views')
            profiles[goal] = item['profile']  # including None; never replace by the new response
    return profiles


def roster():
    plan,pairs,pin = p.locked()
    need(pin==ROSTER,'changed execution plan')
    jobs = p.gate.locked()[0]['jobs']
    legacy = archive.census.controls(plan['identity'])
    starts = []
    for k,pair in pairs.items():
        job = jobs[k]
        witness = p.evidence(pair,RESPONSE)
        starts.append(dict(scene=job['scene'],init=job['init'],trace=witness['trace'],
                           handover=witness['handover'],rgb=witness['rgb'],profiles=history(job,witness,legacy)))
    spec = dict(schema=components.VERSION,identity=plan['identity'],horizon=plan['horizon'],starts=starts)
    return spec,components.digest(spec)


def load(root=HERE):
    parts = {-1:read(root/'pilot.json')}
    files = {root/f'shard{i}.json.gz':i for i in range(p.SHARDS)}
    need(set(root.glob('shard*.json.gz'))<=files.keys(),'unexpected shard')
    for file,i in files.items():
        if not file.exists():
            continue
        raw = gzip.decompress(file.read_bytes())
        docs = json.loads(raw)
        need(raw==encode(docs)+b'\n','noncanonical partition')
        parts[i] = docs
    return parts


def inventory(parts):
    need(-1 in parts and sha(encode(parts[-1]))==PILOT,'pilot changed')
    plan,_,pin = p.locked()
    need(pin==ROSTER,'different execution roster')
    admitted = {}
    for shard,docs in parts.items():
        ids = p.slots(shard)
        need(type(docs) is list and len(ids)==len(docs),'partial partition')
        for i,d in zip(ids,docs,strict=True):
            flags = p.check(i,d)
            trial,_,_ = p.branch(i)
            need(i not in admitted,'duplicate slot')
            admitted[i] = trial,flags,d['result']
    pending = sorted(set(range(len(plan['jobs'])))-admitted.keys())
    return dict(schema='atlas-second-workspace-177-v1',roster=pin,panel=PANEL,reference=archive.PANEL,
                profile=RESPONSE,bindings={str(k):sha(encode(v)) for k,v in parts.items()},
                expected=len(plan['jobs']),measured=len(admitted),pending=pending,complete=not pending,scores=None),admitted


def inputs(admitted):
    spec,pin = roster()
    need(pin==PANEL,'wrong component plan')
    tasks = components.index(spec,pin)
    old = archive.single_rows()
    new = {r['key']:r for _,_,r in admitted.values()}
    issued = {r['key'] for r in p.locked()[0]['jobs']}
    need(len(new)==len(admitted) and new.keys()<=issued and issued.isdisjoint(old) and
         tasks.keys()-old.keys()==issued and len(tasks)==456 and len(tasks.keys()&old.keys())==32,
         'unexpected overlap or missing controls')
    records = old|new
    rows = [dict(proof=proof,result=records[k]) for k,(_,_,proof) in tasks.items() if k in records]
    data = dict(plan_sha256=pin,rows=rows)
    checked = components.score(spec,pin,data)
    need(set(checked['missing'])==issued-new.keys() and checked['measured']==len(admitted)+32 and
         checked['complete']==(len(admitted)==len(issued)),'wrong missing set')
    return (spec,pin,data),checked['scores']


def reference():
    card = read(historical.HERE/'card.json',REFERENCE)
    status,docs = historical.load()
    need(status['complete'] and card['bindings']==status['bindings'],'changed reference evidence')
    spec,data,old,legacy = archive.inputs(docs)
    scores = components.score(spec,archive.PANEL,data)['scores']
    need(encode(scores['sentences'])==encode(card['scores']['comparison']['sentences']),'changed reference join')
    return (spec,archive.PANEL,data),old,legacy
