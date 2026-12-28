"""Read pilot or complete native receipts. No policy, simulator or mutable partial-panel score."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2]/'scripts'), str(HERE.parent/'codex-222-atlas-pack-policies')]
import independent222 as source
from independent222 import read, pin, require
import vla_diag_second_target as api
from independent241 import recount

PILOT = {'molmo':'ba3eaa9d708933f0d0e856c1c7e68965aba48f44bd1e52314af9eb5630df6f75',
         'tbd':'d996b85e4dac918701efb52984b2b76eba31f89ac4c392ca4f2424226190428d'}
# Added only after the pilot and both complete panels are published.
PAIRED = '8cd4f206c9780bd0374d0ae9a9d53083e864845d7b415f4f27641d24c017a257'


def event(scene, row, checked):
    a,b = scene.split('--')[-2:]
    s = row['physical']['streams']
    targets = {k:dict(goal=s['atoms'][k], fingers=s['fingers'][body+'_1'])
               for k,body in [('ar',a),('br',b)]}
    packet = dict(schema=api.VERSION, ticks=560, targets=targets)
    record = api.score(packet)
    require(pin(record)==pin(recount(packet)), 'inconsistent tick recount')
    require(sum(record['end'].values())==checked['targets'], 'local end mismatch')
    f = record['follow']
    metric = checked['retention']
    if f is None:
        require(metric=={record['order']:1},'unresolved order mismatch')
    else:
        require(metric.get(f['leader'])==1 and metric.get('eligible',0)==int(f['remaining']>0), 'order mismatch')
        if f['remaining']:
            require(metric['retained']==int(record['end'][f['leader']]) and
                    metric['finger']==int(f['leader_recontact']), 'first placement mismatch')
    return dict(record, strict=checked['flags']['strict'], tolerant=checked['flags']['tolerant'])


def rows(model, full):
    plan = source.roster()
    by_id = {j['index']:j for j in plan['jobs']}
    remaining = [i for i in by_id if i not in (0,17)]
    output = {}
    bindings = {}
    for shard in range(-1,6 if full else 0):
        file = 'pilot.json' if shard == -1 else f'shard{shard}.json.gz'
        docs = read(source.HERE/f'{model}-{file}')
        bindings[str(shard)] = pin(docs)
        require(bindings['-1']==PILOT[model],'changed pilot')
        ids = [0,17] if shard == -1 else remaining[shard::6]
        for i,doc in zip(ids,docs,strict=True):
            require(i not in output,'duplicate request')
            old = source.receipt(plan,model,i,doc)
            output[i] = event(by_id[i]['proof']['scene'],doc,old)
    require(len(output)==(74 if full else 2),'partial unit')
    if full:
        require(bindings==read(source.HERE/f'card_{model}.json')['bindings'],'unbound fragment')
    return output,bindings


def cohort(records):
    if not records:
        return None
    items = [r['follow'] for r in records]
    counts = Counter(f['stage'] for f in items)
    n = len(items)
    observed = n-counts[None]
    require(observed==sum(counts[s] for s in api.STAGES), 'bad contact partition')
    def count(key):
        return sum(f[key] is True for f in items)
    return dict(n=n, observed=observed, stages={s:counts[s] for s in api.STAGES} if observed else None,
                **{k:count(k) for k in ('touched_by_boundary','never_touched','second_confirmed','straddles_boundary')},
                **{k:count(k) if observed else None for k in ('touched_after','bilateral3_after','leader_recontact')},
                leader_end=sum(r['end'][r['follow']['leader']] for r in records),
                other_end=sum(r['end'][r['follow']['other']] for r in records),
                strict=sum(r['strict'] for r in records), tolerant=sum(r['tolerant'] for r in records))


def summary(data):
    order = Counter(r['order'] for r in data.values())
    ordered = [r for r in data.values() if r['follow'] is not None]
    bounds = {'zero':(0,1),'short':(1,10),'partial':(10,280),'full':(280,561)}
    groups = {name:cohort([r for r in ordered if a<=r['follow']['remaining']<b])
              for name,(a,b) in bounds.items()}
    require(sum(group['n'] for group in groups.values() if group)==order['unique']==len(ordered), 'coverage')
    return dict(n=len(data), order={k:order[k] for k in ('none','tie','unique')}, by_remaining=groups,
                at_least_ten=cohort([r for r in ordered if r['follow']['remaining']>=10]))


def paired(left,right):
    require(left.keys()==right.keys() and left, 'unpaired requests')
    def long(r):
        return r['follow'] is not None and r['follow']['remaining']>=280
    both = [i for i in left if long(left[i]) and long(right[i])]
    same = [i for i in both if left[i]['follow']['leader']==right[i]['follow']['leader']]
    counts = {k:source.paired((left[i]['follow'][k],right[i]['follow'][k]) for i in same)
              for k in ('touched_after','second_confirmed')} if same else None
    return dict(left='molmo',right='tbd',requests=len(left),both_at_least_280=len(both),
                different_leader=len(both)-len(same),same_leader=len(same),on_same_leader=counts)


def build(part):
    require(part in ('pilot','full'),'unknown part')
    full = part=='full'
    if full:
        require(PAIRED is not None and source.compare()==PAIRED,'both published panels required')
        require(read(HERE/'pilot.json')==build('pilot'),'pilot drift')
    models,bindings = {},{}
    for name in PILOT:
        models[name],bindings[name] = rows(name,full)
    return dict(schema='atlas-pack-follow-through-v1',part=part,roster=source.PIN,
                comparison=PAIRED if full else None,bindings=bindings,events=pin(models),
                per_policy={k:summary(v) for k,v in models.items()},
                paired=paired(models['molmo'],models['tbd']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('part',choices=('pilot','full'))
    parser.add_argument('--write',action='store_true')
    args = parser.parse_args()
    doc = build(args.part)
    path = HERE/(args.part+'.json')
    if args.write:
        with path.open('x',encoding='utf-8',newline='\n') as f:
            json.dump(doc,f,sort_keys=True,indent=2)
            f.write('\n')
    require(pin(doc)==pin(read(path)), 'changed summary')
    print(args.part,pin(doc),doc['events'])
    print(doc['paired'])
