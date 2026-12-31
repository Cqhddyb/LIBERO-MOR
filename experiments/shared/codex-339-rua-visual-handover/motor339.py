"""Freeze the motor demonstration crossover before any controller qualification.

The visible identities are not held out of the layout classifier. An unseen
motor target is an object absent from that motor learner's motion examples,
not absence from pretraining, not an object selection or language test.
"""
import argparse
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run339 as live
from run339 import (q, reset, read, require, encode, pin, save, roster, digest)
from train339 import TRAIN, scene, atlas, TAGS

SCHEMA = 'atlas-handback-motor-swap-v1'
ORIGINAL = '346b34ddb22b80c1d38275ac5fdcddf0909c22bdd40405bf35b63902566c979e'
SUBJECTS = (1, 2)
DONOR, COMPANION = 4, 3


@lru_cache(maxsize=1)
def design():
    require(pin(live.contract())==ORIGINAL and q.frozen()['model']==q.plan()['model'], 'changed actors')
    eligible = {tuple(v['triple']) for v in roster.screen()['candidates'] if not v['excluded']}
    shared = tuple(sorted(a for a,b,c in eligible if (b,c)==(DONOR,COMPANION) and f'{a}{b}0' in TRAIN))
    require(shared==SUBJECTS and len(TRAIN)==6, 'wrong intersection')
    historical = {k:roster.load(k,v) for k,v in roster.SOURCES.items() if k!='sightlines'}
    history = {v['start_id']:v['branches'] for v in
               historical['reset']['rows']+historical['census']['new_pairs']}
    demos = {k:roster.load(k,v)['rows'] for k,v in roster.DEMOS.items()}
    inputs, requests, words = {}, {}, {}
    for a in SUBJECTS:
        owner = str(a)
        donor = scene(a,DONOR)
        source = q.frozen()['starts'][f'{a}{DONOR}0']['reset']
        require(encode(history[donor.start(0)['start_id']][0]) == encode(source), 'wrong donor start')
        inputs[owner] = {}
        for goal in ('ap-br','ar-bp'):
            request = donor.compile(0,goal)[0]['request_id']
            key = pin(['atlas-dual-pick-geometry-v1','atlas-exam-pose-v1',request,source['trace'],source['end'],560])
            matches = [(k,r) for k,rows in demos.items() for r in rows if r['key']==key]
            require(len(matches)==1, 'missing or ambiguous historical trial '+owner+goal)
            name,r = matches[0]
            require(pin(r['physical'])==r['replay'], 'unverified demonstration')
            inputs[owner][goal[:2]] = dict(key=key, archive=name, scene=donor.id, request=request,
                                           goal=goal, commands=r['physical']['commands'], replay=r['replay'])
        for companion,tags in ((DONOR,('0p','0r')), (COMPANION,TAGS)):
            s = scene(a,companion)
            for tag in tags:
                layout,goal = int(tag[0]),'a'+tag[1]
                mid = owner+str(companion)+tag
                meta,bddl = s.compile(layout,goal)
                require(sha256(bddl.encode()).hexdigest()==meta['bddl_sha256'], 'file mismatch')
                branches = history[s.start(layout)['start_id']]
                require(roster.eligible(branches), 'not a qualified source')
                text = s.detail(goal)['instruction']
                require(words.setdefault(text,goal)==goal, 'inconsistent direction')
                requests[mid] = dict(scene=s.id, goal=goal, layout=layout, request=meta['request_id'],
                                     seed=meta['seed'], bddl=meta['bddl_sha256'], state=branches[0],
                                     instruction=pin(text), target=owner, gate=companion==DONOR)
    require(len(inputs)==2 and len({k['key'] for bank in inputs.values() for k in bank.values()})==4 and
            len(requests)==len({r['request'] for r in requests.values()})==12 and
            len({r['seed'] for r in requests.values()})==6 and len(words)==4, 'not the matched panel')
    require({r['seed'] for r in requests.values() if not r['gate']}.isdisjoint(
            r['seed'] for r in q.train.schedule().values()), 'reused image start')
    return dict(schema=SCHEMA, protocol=ORIGINAL, vision=q.FIT, donors=inputs, requests=requests,
                words=pin(words), implementation=digest(Path(__file__)))


def fit_one(sample, directory):
    src = directory/sample['key']
    lock, receipt = read(src/'lock.json'), read(src/'receipt.json')
    raw = np.load(src/'actions.npy', allow_pickle=False)
    require(lock['init']==0 and lock['scene']==sample['scene'] and lock['goal']==sample['goal'] and
            lock['key']==receipt['key']==sample['key'] and raw.dtype.str=='<f4' and raw.shape==(560,7) and
            pin(receipt['physical'])==sample['replay'] and
            receipt['physical']['commands']==sha256(raw.tobytes()).hexdigest()==sample['commands'], 'source mismatch')
    model = roster.base.fit(raw[:280])
    tape = np.vstack([roster.base.propose(model,t) for t in range(0,280,10)]).clip(-1.,1.).astype('<f4')
    require(np.isfinite(tape).all() and np.all(tape[:80,6]==-1.) and np.all(tape[80:220,6]==1.) and
            np.all(tape[220:,6]==-1.), 'incompatible phase')
    record = dict(source=sample['key'], sign=roster.base.sign(model),
                  weights=sha256(b''.join(v.astype('<f8').tobytes() for v in model)).hexdigest(),
                  fitted=sha256(tape.tobytes()).hexdigest(), prefix=sha256(raw[:140].tobytes()).hexdigest(),
                  changed=int(np.any(tape!=raw[:280],axis=1).sum()))
    return model,record


def parameters(who, roots):
    """Read only the designated pair; never give another bank's tape to an actor."""
    require(who in ('1','2'), 'unknown bank')
    models, records = {}, {}
    for g,row in design()['donors'][who].items():
        matches = [r for r in roots if (r/row['key']).is_dir()]
        require(len(matches)==1, 'expected one private source for '+who+g)
        models[g],records[g] = fit_one(row,matches[0])
    require(all(np.array_equal(roster.base.propose(models['ap'],t),roster.base.propose(models['ar'],t))
                for t in range(0,140,10)), 'mismatched command prefix')
    return models,records


def check_fit(doc):
    reg = design()
    require(set(doc)=={'plan','banks'} and doc['plan']==pin(reg) and set(doc['banks'])=={'1','2'}, 'wrong roster')
    for who,bank in doc['banks'].items():
        require(set(bank)=={'ap','ar'}, 'missing direction')
        for goal,row in bank.items():
            require(set(row)=={'source','sign','weights','fitted','changed','prefix'} and
                    row['source']==reg['donors'][who][goal]['key'] and type(row['sign']) is int and
                    row['sign'] in (-1,1) and type(row['changed']) is int and 0<row['changed']<=280 and
                    all(reset.valid(row[k]) for k in ('weights','fitted','prefix')), 'wrong fit')
        require(bank['ap']['sign']==-bank['ar']['sign'] and bank['ap']['prefix']==bank['ar']['prefix'],
                'directions not matched')
    return dict(plan=pin(reg), fits=pin(doc), sources=4, distinct_tapes=len(
                {row['fitted'] for b in doc['banks'].values() for row in b.values()}), score=None)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--design',type=Path)
    mode.add_argument('--check',type=Path)
    mode.add_argument('--fit',type=Path)
    cli.add_argument('--plan')
    cli.add_argument('--source',type=Path,nargs='+')
    cli.add_argument('--seal')
    args = cli.parse_args()
    reg = design()
    if args.design:
        require(not args.source and not args.plan and not args.seal,'design only')
        save(args.design,reg)
        print(pin(reg),len(reg['requests']))
    else:
        require(args.plan==pin(reg), 'changed plan')
        if args.fit:
            require(args.source and not args.seal, 'needs historical demonstrations')
            result = dict(plan=pin(reg),banks={w:parameters(w,args.source)[1] for w in ('1','2')})
            print(check_fit(result))
            save(args.fit,result)
        else:
            result = read(args.check)
            require(not args.source and reset.valid(args.seal) and args.seal==pin(result), 'wrong seal')
            print(check_fit(result))
