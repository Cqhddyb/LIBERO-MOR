"""Recount the committed physical evidence and export only witnessed requests for evaluation."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path

import run221 as run
from run221 import HERE, bank, encode, g, need, pack, plan, read, save, sha

PILOT = 'e23c82561561244660611ba056d2c08557960e8e9685d4e3e9c56d6df778200e'
REST = '726110a3896e5fe26318808752b73f48bca6cc05e65bdfcac1a66be0732b2ec4'


def evidence():
    early = read(HERE/'pilot.json')
    need(len(early)==4 and sha(encode(early))==PILOT,'pilot mismatch')
    tail = HERE/'rest.json.gz'
    if not tail.exists():
        need(REST is None,'missing committed evidence')
        return early
    raw = gzip.decompress(tail.read_bytes())
    docs = json.loads(raw)
    need(type(docs) is list and len(docs)==78 and encode(docs)+b'\n'==raw and sha(encode(docs))==REST,
         'missing or changed control')
    return early+docs


def annotate(i,receipt):
    flags = run.inspect(i,receipt)
    job = run.job(i)
    scene = g.scene(job['slot'])
    streams = receipt['physical']['streams']
    a = streams['atoms']['ar'][280:]
    f = streams['fingers'][bank.inst(scene.a)][280:]
    interruptions = None
    if flags['settled_at_280']:
        pred = {i for i,k in enumerate(a) if k in '02'}
        support = {i for i,k in enumerate(a) if k in '01'}
        touches = {i for i,k in enumerate(f) if k!='0'}
        union = pred|support|touches
        need(len(union)==flags['loss_ticks'] and (min(union)+281 if union else None)==flags['first_loss_tick'],
             'second segment mismatch')
        interruptions = dict(predicate=bool(pred),direct_contact=bool(support),finger=bool(touches),
                             only_direct_contact=bool(support and not pred and not touches))
    return dict(index=i,scene=scene.id,cell=scene.arena+'--'+scene.receiver,semantic=job['semantic'],
                interruptions=interruptions,**flags)


def summarize(rows):
    early = [x for x in rows if x['settled_at_280']]
    qualified = [x for x in rows if x['witnessed']]
    effects = {k:sum(r['interruptions'][k] for r in early)
               for k in ('predicate','direct_contact','finger','only_direct_contact')}
    fields = ('strict','tolerant','other_run3','followed','both_gripped','both_lifted','both_carried',
              'wrong_plate','both_supported_released','settled_first_end','settled_second_end')
    return dict(n=len(rows),semantics=len({x['semantic'] for x in rows}),witnessed=len(qualified),
                witnessed_semantics=len({x['semantic'] for x in qualified}),strict20=sum(x['strict20'] is True for x in rows),
                **{k:sum(r[k] for r in rows) for k in fields},
                first=dict(eligible=len(early),retained=sum(r['retained'] for r in early),
                           lost=sum(not r['retained'] for r in early),any_gap=sum(bool(r['loss_ticks']) for r in early),
                           gap_then_retained=sum(bool(r['loss_ticks']) and r['retained'] for r in early),
                           gap_ticks=sum(r['loss_ticks'] for r in early),exploratory=effects))


def aggregate(docs):
    jobs,pin = plan.locked()
    need(len(docs) in (4,82) and sha(encode(docs[:4]))==PILOT,'incomplete or altered panel')
    rows = [annotate(i,row) for i,row in enumerate(docs)]
    need(len({row['physical']['states'] for row in docs})==len(rows),'trajectory reused')
    result = dict(schema='joint-packing-control-v1',plan=pin,pilot=PILOT,registered=len(jobs),
                  physical_controls=len(rows),ticks=560*len(rows),cpu_replay_ticks=560*len(rows),
                  new_scenes=0,new_policy_trials=0,summary=None)
    if len(rows)<len(jobs):
        return result
    pairs = defaultdict(list)
    for r in rows:
        pairs[r['semantic']].append(r)
    matches = Counter(sum(r['witnessed'] for r in group) for group in pairs.values() if len(group)==2)
    need(len(pairs)==61 and sum(matches.values())==21 and all(1<=len(v)<=2 for v in pairs.values()),'bad overlap')
    result['summary'] = dict(all=summarize(rows),outside_pilot=summarize(rows[4:]),
             cells={k:summarize([r for r in rows if r['cell']==k]) for k in sorted({r['cell'] for r in rows})},
             shared_semantics=dict(neither=matches[0],one=matches[1],both=matches[2]),
             accepted=[r['index'] for r in rows if r['witnessed']],
             unconfirmed=[r['index'] for r in rows if not r['witnessed']])
    result['receipts'] = sha(encode(docs))
    return result


def export(root,doc):
    """Only the evaluator should see this directory. Never pass the goal file or manifest to a policy."""
    need(doc['summary'] is not None,'unfinished evidence')
    root.mkdir(parents=True)
    entries = []
    for i in doc['summary']['accepted']:
        job = run.job(i)
        meta = pack.export(job['scene'],root/f'{i:03d}')
        need(meta['bddl_sha256']==job['bddl'] and meta['semantic_id']==job['semantic'] and
             meta['request_id']==job['request'],'wrong export')
        entries.append(dict(index=i,request=job['request'],trace=job['trace'],end=job['end'],witness=job['key']))
    save(root/'manifest.json',dict(card=sha(encode(doc)),entries=entries))


def check(write=False,out=None):
    doc = aggregate(evidence())
    f = HERE/'card.json'
    if doc['summary'] is None:
        need(not f.exists() and not write and out is None,'partial export')
        return doc
    if write:
        save(f,doc)
    need(encode(read(f))==encode(doc),'changed summary')
    if out is not None:
        export(out,doc)
    return doc


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write',action='store_true')
    ap.add_argument('--out',type=Path)
    doc = check(**vars(ap.parse_args()))
    print(sha(encode(doc)))
    print(json.dumps(doc,sort_keys=True,indent=2))
