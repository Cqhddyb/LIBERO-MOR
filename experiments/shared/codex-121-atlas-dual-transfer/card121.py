"""Rebuild the two-object reference layer. A partial run never yields a leaderboard score."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

from layer121 import ATTEMPT, REFERENCE, RESPONSE, reference
from run121 import BUDGET, HERE, SHARDS, bank, base, encode, need, read, read_receipt, save, sha, slots
import vla_diag_atlas_panel as panel

PILOT = 'cd6123ab872a4a6a57baf3a8b7344461c27218b15e3084b472a3389d11c13a86'


def partition(plan,proof,shard,docs):
    ids = slots(proof,shard)
    need(type(docs) is list and len(docs)==len(ids),'incomplete shard')
    for i,doc in zip(ids,docs,strict=True):
        read_receipt(plan,proof,i,doc,RESPONSE)
        need(type(doc['slot']) is int,'non-integer job')
    if shard==-1:
        need(sha(encode(docs))==PILOT,'first pair changed')
    return dict(zip(ids,docs,strict=True))


def validate_events(row):
    proc = row['physical']['process']
    term,coll = proc['terminal'],proc['collateral']
    grips,closes = proc['stable_grips'],proc['close_segments']
    for starts in [closes,*grips.values()]:
        need(all(type(i) is int and 3<=i<=BUDGET for i in starts) and
             all(b-a>=6 for a,b in zip(starts,starts[1:])),'impossible grip or close segment')
    # A three-tick streak on any target need not be a three-tick streak on one named target.
    same_target = min((i for t in grips.values() for i in t),default=None)
    grasp = term['grasp_first']
    need(len(grips)==2 and (grasp is None or type(grasp) is int and 3<=grasp<=BUDGET) and
         (same_target is None or grasp is not None and grasp<=same_target), 'grip trace mismatch')
    need(term['strict']==(term['goal_maintained'] and not term['terminal_contact_steps']) and
         proc['targets_released']==not_touching(grips,term['terminal_contact_steps']), 'terminal mismatch')
    bystander, = coll['by_body'].values()
    need(bystander['within_limits']==(bystander['max_mm']<=10+1e-9 and bystander['max_deg']<=10+1e-9) and
         coll['contact_ticks']==bystander['contact_ticks'] and
         coll['minimal_effect']==(coll['contact_ticks']<=2 and bystander['within_limits']), 'collateral mismatch')
    tolerant = term['goal_maintained'] and proc['targets_released'] and coll['minimal_effect']
    extra = len(closes)>2
    retry = any(len(times)>1 for times in grips.values())
    brush = coll['minimal_effect'] and coll['contact_ticks']>0
    first = tolerant and term['strict'] and not brush and len(closes)==2 and all(len(v)==1 for v in grips.values())
    quality = dict(tolerant=tolerant,first_pass=first,non_first_pass=tolerant and not first,
                   with_extra_close=tolerant and extra,with_regrasp=tolerant and retry,
                   with_light_contact=tolerant and brush,other_non_first=tolerant and not (first or extra or retry or brush))
    need(proc['extra_close'] is extra and proc['regrasp'] is retry and encode(proc['quality'])==encode(quality),
         'retry or quality mismatch')
    return dict(touch=term['touch_first'] is not None,grasp=term['grasp_first'] is not None,
                both_grasped=all(bool(t) for t in grips.values()),ever_strict=term['strict_first'] is not None,
                minimal_collateral=coll['minimal_effect'],**{k:term[k] for k in
                ('strict','relaxed','goal_maintained','strict20','followed','endpoint_strict_loss',
                 'any_later_strict_loss','other_run3')},extra_close=extra,regrasp=retry,**quality)


def not_touching(targets,contacts):
    return not set(targets).intersection(contacts)


def envelope(plan,proof,slot,doc):
    j = plan['jobs'][slot]
    state = proof['rows'][slot//2]['cpu'][0]['end']
    item = base.breadth.item(j['scene'],j['init'],j['goal'],state)
    need(j['semantic']==item['semantic'],'semantic drift')
    return item,dict(request_id=item['request_id'],handover=state,result=doc['result'])


def measure(plan,proof,docs):
    pairs = [envelope(plan,proof,i,docs[i]) for i in sorted(docs)]
    tasks = dict(schema=base.breadth.VERSION,layer='dual-transfer-reference-121',budget=BUDGET,
                 items=[meta for meta,_ in pairs])
    pin = base.breadth.digest(tasks)
    data = dict(plan_sha256=pin,identity=plan['identity'],rows=[row for _,row in pairs])
    result = base.breadth.score(tasks,pin,data,revision_identity_sha256=base.IDENTITY)
    need(result['complete'] and len(docs)==result['scores']['tasks']==result['scores']['group_macro']['semantic']['groups']
         and 2*result['scores']['group_macro']['scene_id']['groups']==len(docs),'unpaired or duplicate semantic task')
    records = [validate_events(r['result']) for _,r in pairs]
    events = {k:panel.rate([r[k] for r in records]) for k in records[0]}
    scores = result['scores']
    for k in set(events).intersection(scores['episode_rates']):
        v = scores['episode_rates'][k]
        need((v['n'],v['yes'])==(events[k]['d'],events[k]['n']),'different opportunity counts')
    spans = {name:[] for name in ('exclusive_boundary','shared_boundary')}
    for i in sorted(docs):
        clock = docs[i]['result']['online']['clock']['full']
        key = 'exclusive_boundary' if docs[i]['exclusive_at_end'] else 'shared_boundary'
        spans[key].append(base.breadth.times(clock,BUDGET))
    return dict(roster=pin,episodes=len(docs),steps=len(docs)*BUDGET,policy_calls=47*len(docs),events=events,
                clocks={k:base.breadth.summarize_time(v) for k,v in spans.items()},first_strict_clock=scores['first_strict'],
                strict_macro=scores['group_macro'],dual=scores['dual'])


def combine(plan,proof,parts):
    need(-1 in parts and set(parts)<=set(range(-1,SHARDS)),'missing pilot or unknown part')
    docs = {}
    for shard,rows in parts.items():
        docs.update(partition(plan,proof,shard,rows))
    required = {i for k in proof['pairs'] for i in (2*k,2*k+1)}
    need(len(required)==178 and len(docs)==sum(map(len,parts.values())) and set(docs)<=required,'unexpected key')
    for doc in docs.values():
        validate_events(doc['result'])
    report = dict(admission=REFERENCE,profile=RESPONSE,unscored_original=ATTEMPT,expected=len(required),
                  measured=len(docs),pending=sorted(required-set(docs)),complete=set(docs)==required,scores=None,
                  bindings={str(n):sha(encode(rows)) for n,rows in parts.items()})
    if report['complete']:
        by_room = {}
        for arena in sorted(bank.ARENAS):
            sub = {i:d for i,d in docs.items() if bank.SCENES[plan['jobs'][i]['scene']].arena==arena}
            by_room[arena] = measure(plan,proof,sub)
        report['scores'] = dict(all=measure(plan,proof,docs),by_workspace=by_room)
    return report


def check(source=None,shard=None,write=False):
    plan,proof = reference()
    if source is not None:
        need(shard is not None and shard>=0,'choose a non-pilot shard')
        docs = [read(source/f'{i:03d}.json') for i in slots(proof,shard)]
        partition(plan,proof,shard,docs)
        raw = encode(docs)+b'\n'
        need(not any(k in raw for k in (b'/home/',b'/data/',b'GPU-',b'http:',b'https:',b'\\')), 'private metadata')
        with (HERE/f'shard{shard}.json.gz').open('xb') as f:
            f.write(gzip.compress(raw,mtime=0))
    parts = {-1:read(HERE/'pilot.json')}
    for n in range(SHARDS):
        file = HERE/f'shard{n}.json.gz'
        if file.is_file():
            raw = gzip.decompress(file.read_bytes())
            rows = json.loads(raw)
            need(raw==encode(rows)+b'\n','noncanonical records')
            parts[n] = rows
    result = combine(plan,proof,parts)
    if write:
        need(result['complete'],'no final score on incomplete runs')
        save(HERE/'card.json',result)
    if (HERE/'card.json').exists():
        need(encode(result)==encode(read(HERE/'card.json')),'published card mismatch')
    return result


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--from-dir',type=Path)
    p.add_argument('--shard',type=int,choices=range(SHARDS))
    p.add_argument('--write',action='store_true')
    args = p.parse_args()
    card = check(args.from_dir,args.shard,args.write)
    print('Dual reference | verified',card['measured'],'/',card['expected'])
    if not card['complete']:
        print('Incomplete: no totals or rankings.')
        raise SystemExit(2)
    for name,stats in [('all',card['scores']['all']),*card['scores']['by_workspace'].items()]:
        print(name,'|',stats['episodes'],'episodes |',stats['events']['strict'],'| pairs',stats['dual']['pairs'])
