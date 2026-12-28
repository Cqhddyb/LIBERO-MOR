"""Verify new policy receipts against the witnessed starts and the two archived component panels."""
import argparse
from functools import lru_cache
import gzip
import json
from math import fsum

import run222 as r
from run222 import p, HERE, encode, need, read, save, sha
import card191 as previous
from card190 import card as comparison

# Populated only after each independent pilot review. A receipt is not a dispatch grant.
PILOTS = {'molmo':'ba3eaa9d708933f0d0e856c1c7e68965aba48f44bd1e52314af9eb5630df6f75',
          'tbd':'d996b85e4dac918701efb52984b2b76eba31f89ac4c392ca4f2424226190428d'}
BASELINES = {'molmo':'0668b978393e658018297da2b99b206f6e540a4f7905fb10b571a9551268dd61',
             'tbd':'88c3f8662fdb84d8a2044648e03fd3c0c9a49d2a12df3dd4b987bd1fdf665ab9'}


@lru_cache(None)
def reference(name):
    need(name in p.POLICIES,'unregistered policy')
    doc,items = (previous.original.recount() if name=='molmo' else
                 previous.original.recount(previous.p,previous.PLAN,previous.PILOT))
    idx = p.POLICIES.index(name)
    plan = p.locked()[0]
    profile = plan['profiles'][name]
    need(len(items)==doc['verified']==240 and not doc['missing'] and doc['plan']==profile['prior'] and
         doc['profile']==profile['profile'] and sha(encode(doc))==read(previous.p.HERE/'paired.json')['bindings'][idx],
         'inconsistent previous policy card')
    old = [p.first,p.second][idx].locked()[0]
    controls = {}
    for row in plan['jobs']:
        j = row['prior_start']
        if j is None:
            continue
        need(row['proof']==old['starts'][j],'changed historical reset')
        outcomes = {}
        for k,goal in enumerate(old['goals']):
            trial = p.low.LowTrial(row['proof']['scene'],0,goal)
            flags,receipt = items[trial]
            need(receipt['key']==old['keys'][6*j+k] and receipt['key']!=row['keys'][name],
                 'historical component was reassigned')
            outcomes[goal] = flags['strict']
        controls[row['index']] = outcomes
    need(len(controls)==32 and all(set(v)==set(p.bank.ASSIGNMENTS) for v in controls.values()),'missing controls')
    need(sha(encode(controls))==BASELINES[name],'changed historical control join')
    return controls,sha(encode(doc))


def timing(clocks):
    if not clocks:
        return dict(n=0,totals=None)
    return dict(n=len(clocks),totals=dict(ticks=sum(c['ticks'] for c in clocks),
        calls=sum(c['complete_calls'] for c in clocks),**{k:fsum(c[k] for c in clocks)
        for k in ('sim_s','wall_s','blocked_s','wall_minus_sim_s')}))


def retention(flags):
    leaders = [f['placed'][f['leader']] for f in flags if f['leader'] in ('ar','br')]
    eligible = [v for v in leaders if v['after']['observed']>0]
    counts = {k:sum(f['leader']==k for f in flags) for k in ('ar','br','tie')}
    return dict(n=len(flags),**counts,none=sum(f['leader'] is None for f in flags),
                no_followup=len(leaders)-len(eligible),eligible=len(eligible),
                retained=sum(v['end'] for v in eligible),lost=sum(not v['end'] for v in eligible),
                any_gap=sum(v['after']['gap_ticks']>0 for v in eligible),
                gap_then_retained=sum(v['end'] and v['after']['gap_ticks']>0 for v in eligible),
                gap_ticks=sum(v['after']['gap_ticks'] for v in eligible),
                **{k:sum(v['after'][k] for v in eligible) for k in ('predicate','direct_contact','finger','only_contact')})


def summary(rows):
    flags = [x['flags'] for x in rows]
    terms = [f['terminal'] for f in flags]
    strict = [x for x in rows if x['flags']['terminal']['strict']]
    ever = [v for v in terms if v['strict_first'] is not None]
    followed = [v for v in terms if v['followed']]
    need(len(ever)==len(strict)+sum(v['endpoint_strict_loss'] for v in ever) and
         all((v['strict20'] is not None)==v['followed'] for v in terms),'bad strict denominator')
    return dict(n=len(rows),semantics=len({x['semantic'] for x in rows}),strict=len(strict),
                strict_semantics=len({x['semantic'] for x in strict}),
                **{k:sum(f[k] for f in flags) for k in ('tolerant','first_pass','extra_close','regrasp',
                                                      'light_contact','supported_released','wrong_plate')},
                strict_vs_tolerant=comparison.four_way((f['terminal']['strict'],f['tolerant']) for f in flags),
                tolerant_with={k:sum(f['tolerant'] and f[k] for f in flags)
                               for k in ('extra_close','regrasp','light_contact')},
                ever_strict=len(ever),later_strict_gap=sum(v['any_later_strict_loss'] for v in ever),
                strict_lost_by_end=sum(v['endpoint_strict_loss'] for v in ever),
                followed=len(followed),strict20=sum(v['strict20'] for v in followed),
                other_run3=sum(v['other_run3'] for v in terms),
                targets_at_end=[sum(sum(z['end'] for z in f['placed'].values())==k for f in flags) for k in range(3)],
                first_placement=retention(flags))


def components(records,controls):
    need(set(controls)<=set(records),'unmeasured request')
    def count(indices):
        return dict(n=len(indices),joint=sum(records[i]['flags']['terminal']['strict'] for i in indices),
                    ap_br=sum(controls[i]['ap-br'] for i in indices),ar_bp=sum(controls[i]['ar-bp'] for i in indices))
    return {str(k):count([i for i,v in controls.items() if int(v['ar'])+int(v['br'])==k]) for k in range(3)}


def scores(name,records):
    plan = p.locked()[0]
    controls,prior = reference(name)
    rows = [records[j['index']] for j in plan['jobs']]
    need(len(rows)==len(records)==74 and len(controls)==32 and
         len({x['semantic'] for x in rows})==58,'unexpected population')
    clocks = {}
    for hardware in sorted({x['hardware'] for x in rows}):
        samples = [x['clock'] for x in rows if x['hardware']==hardware]
        clocks[hardware] = {k:timing([c[k] for c in samples if c[k] is not None]) for k in ('full','first_strict')}
    return dict(all=summary(rows),prior_card=prior,components=components(records,controls),
                overlap=summary([records[i] for i in sorted(controls)]),
                additional=summary([records[i] for i in sorted(set(records)-set(controls))]),
                cells={k:summary([x for x in rows if x['cell']==k]) for k in sorted({x['cell'] for x in rows})},
                clocks_by_device_class=clocks)


def read_parts(name):
    files = {-1:HERE/f'{name}-pilot.json',**{k:HERE/f'{name}-shard{k}.json.gz' for k in range(p.SHARDS)}}
    need(set(HERE.glob(f'{name}-*.json*'))<=set(files.values()),'unregistered file')
    parts = {}
    for k,path in files.items():
        if path.is_file():
            raw = gzip.decompress(path.read_bytes()) if k>=0 else path.read_bytes().replace(b'\r\n',b'\n')
            values = json.loads(raw)
            need(encode(values)+b'\n'==raw,'non-canonical evidence')
            parts[k] = values
    return parts


def collect(name,parts):
    plan,pin = roster = p.locked()
    need(name in p.POLICIES and pin==r.PLAN and all(type(k) is int and -1<=k<p.SHARDS for k in parts),
         'invalid source or shard')
    need(not parts or (-1 in parts and name in PILOTS and sha(encode(parts[-1]))==PILOTS[name]),
         'unverified pilot')
    records = {}
    for shard,docs in sorted(parts.items()):
        ids = p.ids(plan,shard)
        need(type(docs) is list and len(docs)==len(ids),'partial shard')
        for i,doc in zip(ids,docs,strict=True):
            flags = r.check(roster,name,i,doc)
            scene,j,_ = p.branch(roster,name,i)
            need(i not in records,'duplicate observation')
            records[i] = dict(flags=flags,cell=scene.arena+'--'+scene.receiver,semantic=j['semantic'],
                              hardware=doc['hardware'],clock=doc['online']['clock'])
    pending = sorted({j['index'] for j in plan['jobs']}-set(records))
    return dict(schema='atlas-pack-policy-card-v1',roster=pin,policy=name,expected=74,verified=len(records),
                pending=pending,bindings={str(s):sha(encode(v)) for s,v in parts.items()},
                scores=None if pending else scores(name,records)),records


def check(name,write=False):
    card,records = collect(name,read_parts(name))
    file = HERE/f'card_{name}.json'
    if card['pending']:
        need(not write and not file.exists(),'no partial results')
    else:
        if write:
            save(file,card)
        need(encode(card)==encode(read(file)),'changed model card')
    return card,records


def paired(write=False):
    (a,left),(b,right) = [check(k) for k in p.POLICIES]
    need(not a['pending'] and not b['pending'] and left.keys()==right.keys(),'withhold incomplete comparison')
    def contrast(metric):
        return comparison.four_way((metric(left[i]['flags']),metric(right[i]['flags'])) for i in left)
    result = dict(schema='atlas-pack-policy-comparison-v1',left=a['policy'],right=b['policy'],
                  bindings=[sha(encode(d)) for d in (a,b)],strict=contrast(lambda f:f['terminal']['strict']),
                  tolerant=contrast(lambda f:f['tolerant']),local=contrast(lambda f:f['supported_released']))
    path = HERE/'paired.json'
    if write:
        save(path,result)
    need(encode(read(path))==encode(result),'invalid comparison')
    return result


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('name',choices=[*p.POLICIES,'paired','references'])
    ap.add_argument('--write',action='store_true')
    args = ap.parse_args()
    if args.name=='references':
        for k in p.POLICIES:
            data,pin = reference(k)
            print(k,len(data),pin,sha(encode(data)))
    elif args.name=='paired':
        print(paired(args.write))
    else:
        card,_ = check(args.name,args.write)
        print(args.name,card['verified'],'of',card['expected'],'verified')
        if card['scores'] is not None:
            print(sha(encode(card)),card['scores']['all'])
