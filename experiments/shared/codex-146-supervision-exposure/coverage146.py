"""AT07: bind the finite fine-tuning stream to each dev evaluation, not to a model family."""
from __future__ import annotations

import argparse
from collections import Counter,defaultdict
from hashlib import sha256
from itertools import islice,product
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent/'codex-030-benchmark-execution'
sys.path[:0] = [str(SOURCE),str(HERE.parents[2]/'scripts')]
from vla_diag_supervision import Example,Stage,digest,need,paired
from dev_home import DEV,PAIRS,LAYOUTS
import dev_corpus as corpus
import factor_spec as train
import factor_eval_spec as ev
import factor_statistics as stats

PINS = {
 'dev_corpus.json':'b65858f783dfe9682f87455a13de22a7ec45d1f8619e98445bd3b730d9c535d3',
 'factor_training.json':'2a1cc2646d5e444c4817e21c397abb7464f3964da19ca91cbff1065c654fb6cb',
 'factor_projection.json':'e3e24b98fb38a8c8416d8e1b7b0acb1f6248757fa0f549f5547a47b55e7baa6a',
 'factor_spec.py':'fb0a8f6c39cd2bd615e3ef007cf5710ae6ea1fd763130cea56f7f127e5572158',
 'dev_corpus.py':'5e6445a02b8bcec156e3dfc915754db440e1bb4319d1904969c0a62a351a3ce6',
 'dev_home.py':'20b91ab5dee0f726e3a68d3b0a09310a6d1abb414112f269a79de71837bceb66',
 'factor_eval_spec.py':'9090399b6746c4fb4c81bbf3394a70be8ea2523e6f677e29ae86eb728dff9bfe',
}
TEMPLATE = 'pick-place-basket'
VERSION = 'at07-supervised-sampling-v1'


def inputs():
    docs = {}
    for name,pin in PINS.items():
        p = SOURCE/name
        need(p.resolve(strict=True)==p,'unexpected evidence path')
        data = p.read_bytes().replace(b'\r\n',b'\n')
        need(sha256(data).hexdigest()==pin,'changed source: '+name)
        if name.endswith('.json'):
            docs[name] = json.loads(data)
    return docs['dev_corpus.json'],docs['factor_training.json'],docs['factor_projection.json']


def example(key):
    t,i,setting,letter = key
    need(type(t) is int and t in range(3) and type(i) is int and 20<=i<50 and
         setting in LAYOUTS and letter in ('A','B'),'not a paired development request')
    dest = t if letter=='A' else PAIRS[t]
    return Example(str(t),str(i),TEMPLATE,DEV[dest],setting)


def check_samples(doc):
    sample = {}
    for row in doc['rows']:
        key = tuple(row['key'])
        need(key not in sample and key in corpus.ALL and corpus.target_id(key)==row['target'] and
             example(key).target==DEV[row['target']] and row['cpu'] is True and row['frames']==235 and
             all(stats.is_digest(v) for v in row['files'].values()),'duplicate or wrong supervision')
        sample[key] = row
    need(len(sample)==180 and set(sample)==set(corpus.ALL),'unverified corpus')
    for condition in ('D0','D1'):
        keys = corpus.assignments(condition)
        summary = doc['summary']['conditions'][condition]
        need(len(set(keys))==len(keys)==120 and len({sample[k]['files']['action'] for k in keys})==120 and
             Counter(example(k).target for k in keys)=={target:40 for target in DEV} and
             summary['by_target']==[40]*3 and summary['frames']==28200 and
             sum(k[2]=='swapped' for k in keys)==summary['swapped']==(60 if condition=='D1' else 0),'corpus mismatch')
    return sample


def replay_schedule(seed,step,condition,snapshot):
    keys = corpus.assignments(condition)
    starts = defaultdict(set)
    h = sha256()
    for batch in islice(train.batch_schedule(seed),step*train.ACCUM):
        need(len(batch)==8,'wrong microbatch')
        for j,t in batch:
            need(0<=j<120 and 0<=t<235 and t not in starts[j],'duplicate or invalid sampled position')
            starts[j].add(t)
            h.update(bytes([j,t]))
    n = step*16
    need(h.hexdigest()==snapshot['schedule'] and snapshot['step']==step and snapshot['exposures']==n and
         len(starts)==120 and all(len(s)==n//120 for s in starts.values()),'unverified training stream')
    return [(example(k),len(starts[j])) for j,k in enumerate(keys)]


def block(key,row,snapshot,fit):
    arm,seed,step = key
    condition = arm[2:]
    need(snapshot['weights']==row['weights'] and list(key)==row['key'],'unmatched validation weights')
    records = {k:stats.decode(k,record) for k,record in zip(ev.dev_keys(arm),row['dev'],strict=True)}
    checks = ev.controls(condition)
    need(len(checks)==12 and len(records)==132 and set(records)-set(checks)==set(ev.val_keys()),'incomplete grid')
    fitted = sum(records[k]['requested'] for k in checks)>=9 and fit[1]<fit[0]
    samples = replay_schedule(seed,step,condition,snapshot)
    stage = Stage(stage='dev-finetuning-030',weights=row['weights'],complete=True,samples=samples,
                  expected=step*16,evidence=digest([PINS,key,snapshot]))
    seen = Counter()
    for k in ev.val_keys():
        ex = example(k)
        coverage = stage.lookup(ex,weights=row['weights'])
        need(coverage['source_start']['status']=='absent_in_stage' and coverage['template']['count']==stage.n and
             coverage['target']['count']==stage.n//3,'leaked validation or missing target')
        cell = coverage['target_in_layout']
        expected = (0 if ex.layout=='swapped' else stage.n//6) if condition=='D0' else stage.n//12
        need(cell['count']==expected,'unexpected target-layout exposure')
        seen[ex.layout,cell['status']] += 1
    paired_keys = [(t,i,letter) for t,i,letter in product(range(3),range(40,50),'AB')]
    def outcomes(event):
        return paired((records[t,i,'original',letter][event],records[t,i,'swapped',letter][event])
                      for t,i,letter in paired_keys)
    return dict(key=list(key),weights=row['weights'],schedule=snapshot['schedule'],stage=stage.pin,run=row['run'],
                sampled_positions=stage.n,positions_per_target=stage.n//3,
                target_layout_validation={k:{status:seen[k,status] for status in ('observed','absent_in_stage')}
                                           for k in LAYOUTS},fit_passed=fitted,
                first=outcomes('requested'),strict=outcomes('strict'))


def combine(rows):
    need(len(rows)==3 and sorted(r['key'][1] for r in rows)==list(train.SEEDS) and
         len({(r['key'][0],r['key'][2]) for r in rows})==1,'never pool steps or different interventions')
    return {event:{k:sum(row[event][k] for row in rows) for k in ('n','before','after','lost','gained')}
            for event in ('first','strict')}


def build():
    samples,training,projection = inputs()
    check_samples(samples)
    need(training['corpus']==PINS['dev_corpus.json'] and projection['training_sha256']==PINS['factor_training.json']
         and projection['fields']==list(stats.DEV_FIELDS),'unbound projection')
    weights,fits = stats.training_check(training)
    runs = {(v['arm'],v['seed'],s['step']):s for v in training['runs'] for s in v['snapshots']}
    blocks = []
    receipts = set()
    for key,row in zip(ev.run_keys(),projection['rows'],strict=True):
        need(row['key']==list(key) and row['weights']==weights[key] and stats.is_digest(row['run']) and
             row['run'] not in receipts,'missing or duplicate validation block')
        receipts.add(row['run'])
        if key[2]:
            blocks.append(block(key,row,runs[key],fits[key]))
    need(len({r['weights'] for r in blocks})==len(blocks)==24,'incomplete snapshots')
    summaries = {str(step):{arm:combine([r for r in blocks if r['key'][0]==arm and r['key'][2]==step])
                    for arm in train.ARMS} for step in train.BUDGETS}
    return dict(version=VERSION,sources=PINS,blocks=blocks,by_budget=summaries,
        boundary=dict(runs=len(training['runs']),snapshots=len(blocks),fitted=sum(r['fit_passed'] for r in blocks),
            validation_starts=30,validation_per_snapshot=len(ev.val_keys()),pairs_per_snapshot=60,
            unupdated_blocks_excluded=2,outside_stage='unknown',object_zero_shot_pairs=0,object_zero_shot_sr=None,
            stage_only=True,causal_attribution='not_identified',new_rollouts=0))


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--publish',action='store_true')
    a = ap.parse_args()
    result = build()
    raw = (json.dumps(result,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode()
    target = HERE/'coverage.json'
    if a.publish:
        with target.open('xb') as out:
            out.write(raw)
    need(raw==target.read_bytes().replace(b'\r\n',b'\n'),'coverage mismatch')
    print(digest(result),result['boundary'])
    for step,arms in result['by_budget'].items():
        for arm,row in arms.items():
            print(step,arm,row)
