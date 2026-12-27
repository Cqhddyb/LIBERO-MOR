"""Recount complete partitions of MolmoAct2, and compare to the independently verified TBD panel."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
import sys

import plan174 as p
from plan174 import HERE, bank, base, components, encode, locked, need, read, save, sha
import vla_diag_atlas_paired_components as pairing

OTHER = HERE.parent/'codex-172-atlas-component-controls'
sys.path.insert(0,str(OTHER))
import inputs172 as old
import receipts172 as archived

PILOT = '398edaaa249439a51738ed79c5665061854b0732630d5bea875ca3c8e7f16a69'
ROSTER = '92dcf29312d6d6828a0e11a48ba97259ef35c170efdc1fbb639ed8beaf9a989e'
REFERENCE_CARD = '577e9d1bae7062eb105959bb72a3e71ee93153e0cdf1572159d64990a016c9a1'


def load(root=HERE):
    parts = {-1:read(root/'pilot.json')}
    paths = {root/f'shard{s}.json.gz':s for s in range(p.SHARDS)}
    need(set(root.glob('shard*.json.gz'))<=paths.keys(),'unregistered partition')
    for file,s in paths.items():
        if file.exists():
            raw = gzip.decompress(file.read_bytes())
            rows = json.loads(raw)
            need(raw==encode(rows)+b'\n','noncanonical partition')
            parts[s] = rows
    return parts


def collect(parts):
    spec,jobs,_,pin = locked()
    need(pin==ROSTER and -1 in parts and sha(encode(parts[-1]))==PILOT,'pilot or roster changed')
    admitted = {}
    for s,docs in parts.items():
        slots = p.slots(s)
        need(type(docs) is list and len(docs)==len(slots),'partial partition')
        for i,d in zip(slots,docs,strict=True):
            need(i not in admitted,'duplicate slot')
            flags = p.check(i,d)
            trial,_,proof,_,_ = p.branch(i)
            admitted[i] = (trial,flags,dict(proof=proof,result=d['result']))
    data = dict(plan_sha256=pin,rows=[admitted[i][2] for i in sorted(admitted)])
    status = components.score(spec,pin,data)
    missing = [i for i in range(len(jobs)) if i not in admitted]
    need(len(admitted)==status['measured'] and {jobs[i][0] for i in missing}==set(status['missing']) and
         status['complete']==(not missing),'wrong receipt inventory')
    report = dict(schema='atlas-molmo-components-174-v1',plan=pin,profile=p.PROFILE,
                  bindings={str(k):sha(encode(v)) for k,v in parts.items()},expected=len(jobs),
                  measured=len(admitted),pending=missing,complete=not missing,scores=None)
    return report,admitted,data,status['scores']


def summarize(rows,budget):
    metrics = [r for _,r,_ in rows]
    rates = {k:base.breadth.rate([r[k] for r in metrics if r[k] is not None]) for k in metrics[0]
             if k not in ('full','first','progress')}
    calls = sum(len(d['result']['online']['query_ticks']) for _,_,d in rows)
    n = len(rows)
    need(rates['strict20']['n']==rates['followed']['yes'] and rates['lost_by_end']['n']==rates['ever_strict']['yes']
         and rates['strict']['yes']+rates['lost_by_end']['yes']==rates['ever_strict']['yes'] and
         n*budget==calls*10 and all(r['full'][1]==t['result']['online']['clock']['full']['sim_s'] and
         t['result']['online']['clock']['full']['ticks']==budget for _,r,t in rows),'wrong horizon or opportunities')
    return dict(episodes=n,steps=n*budget,policy_calls=calls,events=rates,
                starts=len({(t.scene_id,t.init) for t,_,_ in rows}),
                scene_tasks=len({(t.scene_id,t.goal) for t,_,_ in rows}),
                full=base.breadth.summarize_time([m['full'] for m in metrics]),
                first_strict=base.breadth.summarize_time([m['first'] for m in metrics if m['first'] is not None]))


def reference():
    card = read(OTHER/'card.json',REFERENCE_CARD)
    status,docs = archived.load()
    need(status['complete'] and card['bindings']==status['bindings'],'prior evidence mismatch')
    spec,data,_,_ = old.inputs(docs)
    scores = components.score(spec,old.PANEL,data)['scores']
    need(encode(scores['sentences'])==encode(card['scores']['comparison']['sentences']),'prior panel changed')
    return spec,old.PANEL,data


def aggregate(admitted,data,comparison):
    spec = locked()[0]
    need([comparison['by_layer'][k]['sentences'] for k in components.LAYERS]==[178,0,0], 'response drift')
    results = {}
    for label,budget,count in (('single',280,356),('dual',560,178)):
        rows = [row for _,row in sorted(admitted.items()) if (row[0].goal in components.ATOMS)==(budget==280)]
        need(len(rows)==count,'wrong request count')
        rooms = sorted({t.scene.arena for t,_,_ in rows})
        results[label] = dict(all=summarize(rows,budget),by_workspace={
            w:summarize([r for r in rows if r[0].scene.arena==w],budget) for w in rooms})
    paired = pairing.compare(reference(),(spec,ROSTER,data))
    need(paired['complete'] and paired['scores']['layer_counts']==[[162,0,0],[15,0,0],[1,0,0]],
         'wrong predeclared common subset')
    return dict(**results,component=comparison,reference=REFERENCE_CARD,paired=paired)


def recount(write=False,folder=None):
    status,admitted,data,comparison = collect(load())
    if status['complete']:
        status['scores'] = aggregate(admitted,data,comparison)
    path = HERE/'card.json'
    if write:
        need(status['complete'],'cannot publish partial results')
        save(path,status)
    if path.exists():
        need(encode(status)==encode(read(path)),'published card mismatch')
    if folder is not None:
        need(status['complete'],'cannot export partial results')
        folder.mkdir()
        save(folder/'plan.json',locked()[0])
        save(folder/'results.json',data)
    return status


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write',action='store_true')
    parser.add_argument('--export',type=Path)
    args = parser.parse_args()
    status = recount(args.write,args.export)
    print('Verified',status['measured'],'of',status['expected'],'| plan',status['plan'])
    if not status['complete']:
        print('Missing partitions: no scores.')
        raise SystemExit(2)
    s = status['scores']
    for k in ('single','dual'):
        g = s[k]['all']
        print(k,g['episodes'],{m:g['events'][m] for m in ('strict','tolerant','local','first_pass','lost_by_end')})
    print('Common policy strata (TBD then Molmo):',s['paired']['scores']['common']['paired'])
