"""No aggregate claims until all registered trajectories have a verified receipt."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import plan182 as p
from plan182 import HERE, PROFILE, bank, components, encode, need, read, save, sha
import card174 as first
import card177 as previous
import vla_diag_atlas_workspace_transfer as transfer
import vla_diag_atlas_workspace_overlap as overlap
import vla_diag_atlas_paired_components as pairing

PILOT = '74b1978a7fdb689ea4934d3ea2c7f54cb368f56ba56ae7ca71252d6a1a0f72e9'
PLAN = 'cbe7da25591bdacbe277cc078f6f452434f0b0f82f1445c82da52c9afba5539c'
PARENT = '1521a94844d1890a02d4eb6b5403b84bd26a9edbb3dd50874a6e7ed5ba532423'


def collect(parts):
    plan,jobs,_,pin = p.locked()
    need(pin==PLAN and -1 in parts and sha(encode(parts[-1]))==PILOT,'wrong roster or pilot')
    records = {}
    for shard,docs in parts.items():
        slots = p.slots(shard)
        need(type(docs) is list and len(docs)==len(slots),'partial partition')
        for i,d in zip(slots,docs,strict=True):
            need(i not in records,'duplicate result')
            t,_,proof,_,_ = p.branch(i)
            records[i] = t,p.check(i,d),dict(proof=proof,result=d['result'])
    data = dict(plan_sha256=pin,rows=[records[i][2] for i in sorted(records)])
    check = components.score(plan,pin,data)
    missing = sorted(set(range(len(jobs)))-records.keys())
    need(check['complete']==(not missing) and set(check['missing'])=={jobs[i][0] for i in missing},
         'inconsistent missing results')
    report = dict(schema='atlas-molmo-workspaces-182-v1',plan=PLAN,original=p.FIRST,profile=PROFILE,
                  source=PARENT,pilot=PILOT,bindings={str(s):sha(encode(v)) for s,v in parts.items()},
                  complete=not missing,expected=len(jobs),measured=len(records),pending=missing,scores=None)
    return report,records,(plan,pin,data),check['scores']


def sources():
    original,_,results,_ = first.collect(first.load())
    old = read(first.HERE/'card.json',previous.MOLMO)
    need(original['complete'] and old['bindings']==original['bindings'],'unbound first Molmo panel')
    reference = read(previous.HERE/'card.json',PARENT)
    status,rows = previous.inventory(previous.load())
    need(status['complete'] and status['bindings']==reference['bindings'],'unbound second TBD panel')
    left = previous.reference()[0],previous.inputs(rows)[0]
    right = first.locked()[0],p.FIRST,results
    need(pairing.sites(left[0][0])==pairing.sites(right[0]) and
         pairing.sites(left[1][0])==pairing.sites(p.locked()[0]),'different starts')
    return left,right,reference['scores']['coverage']


def coverage(old,new,prior):
    before,after = map(previous.keys,(old,new))
    counts = previous.archive.census.counts
    need(before.isdisjoint(after) and counts(before)==prior['molmo'] and len(after)==456,
         'wrong policy union')
    return dict(either=prior['either'],molmo=counts(before|after),previous_model_requests=prior['model_requests'],
                model_requests=prior['model_requests']+len(after),additional_distinct_requests=0)


def summarize(rows,budget):
    need(rows and budget in (280,560),'missing partition or unsupported interval')
    out = first.summarize(rows,budget)
    flags = [f for _,f,_ in rows]
    out['strict_and_tolerant'] = sum(f['strict'] and f['tolerant'] for f in flags)
    out['final_local_histogram'] = ([sum(f['progress']['final_local']==i for f in flags) for i in range(3)]
                                    if budget==560 else None)
    return out


def aggregate(records,left,right,prior,comparison):
    need([comparison['by_layer'][k]['sentences'] for k in components.LAYERS]==[152,0,0],
         'unmatched component controls')
    out = {}
    for label,budget,n in [('single',280,304),('dual',560,152)]:
        rows = [r for _,r in sorted(records.items()) if (r[0].goal in components.ATOMS)==(budget==280)]
        need(len(rows)==n,'wrong atomic or joint count')
        out[label] = dict(all=summarize(rows,budget),by_workspace={
            w:summarize([r for r in rows if r[0].scene.arena==w],budget) for w in bank.ARENAS})
    workspaces = transfer.compare(*right,PROFILE)
    common = overlap.compare(left,right,[previous.RESPONSE,PROFILE])
    paired = pairing.compare(left[1],right[1])
    need(all(z['complete'] for z in (workspaces,common,paired)) and
         paired['scores']['layer_counts']==[[144,0,0],[8,0,0],[0,0,0]],'incomplete cross-policy comparisons')
    for label,n in [('single',4),('dual',2)]:
        groups = [r[label] for r in workspaces['scores'].values()]
        need(sum(v['observed_pair_slots'] for v in groups)==90*n and sum(v['eligible'] for v in groups)==75*n,
             'wrong number of partner graphs')
        for k,v in common['scores'].items():
            need(v[label]['request_pairs']<=workspaces['scores'][k][label]['same_layout']['request_pairs'],
                 'wrong opportunity intersection')
    return dict(out,component=comparison,paired=paired,workspaces=workspaces,overlap=common,
                coverage=coverage(right[0][0],right[1][0],prior))


def recount(write=False,folder=None):
    report,items,current,summary = collect(first.load(HERE))
    if not report['complete']:
        need(not write and folder is None and not (HERE/'card.json').exists(),'cannot publish missing work')
        return report
    left,old,prior = sources()
    right = old,current
    report['scores'] = aggregate(items,left,right,prior,summary)
    if write:
        save(HERE/'card.json',report)
    if (HERE/'card.json').exists():
        need(encode(report)==encode(read(HERE/'card.json')),'published card drift')
    if folder:
        folder.mkdir()
        for name,panels in zip(overlap.NAMES,(left,right),strict=True):
            for number,(plan,pin,data) in enumerate(panels):
                save(folder/f'{name}{number}-plan.json',plan)
                save(folder/f'{name}{number}-results.json',data)
                print(name,number,pin)
    return report


def display(scores):
    print('New MolmoAct2 trials | strict | tolerant | first pass | lost / ever | strict20 / followed')
    for name in ('single','dual'):
        a = scores[name]['all']
        parts = []
        for key in ('strict','tolerant','first_pass','lost_by_end','strict20'):
            v = a['events'][key]
            parts.append(f"{v['yes']}/{v['n']}" if v['n'] else 'NA')
        print(name,*parts,sep=' | ')
    print('Common layout numbers | model | strict in first / second / both | pairs | object groups')
    for panel in scores['overlap']['scores'].values():
        for label in ('single','dual'):
            row = panel[label]
            for m,model in zip(overlap.NAMES,('TBD-VLA','MolmoAct2'),strict=True):
                v = row[m]['metrics']['strict']
                print(' -> '.join(panel['order']),label,model,
                      ' / '.join(str(n) for n in (v['both']+v['first_only'],v['both']+v['second_only'],v['both'])),
                      row['request_pairs'],row['object_groups'],sep=' | ')
    counts = scores['coverage']
    print('Atlas clean union | distinct requests',counts['either']['requests'],
          '| model-request records',counts['model_requests'],'| not additional tasks')


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--export',type=Path)
    ap.add_argument('--write',action='store_true')
    args = ap.parse_args()
    doc = recount(args.write,args.export)
    print('Verified',doc['measured'],'of',doc['expected'])
    if not doc['complete']:
        raise SystemExit(2)
    display(doc['scores'])
