"""Audit new clean trials, count distinct tasks, and pair both independently checked workspaces."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

from inputs177 import HERE, PANEL, REFERENCE, RESPONSE, archive, bank, components, encode, historical
from inputs177 import inputs, inventory, load, need, p, read, reference, sha
from plan177 import save
import vla_diag_atlas_workspace_transfer as transfer

MOLMO = '049bc61e574b37edec34ea92c9a8d035c5098f492cdfc98a026a8548260898b1'


def keys(spec):
    return {(s['scene'],s['init'],g) for s in spec['starts'] for g in bank.ASSIGNMENTS}


def second_policy(first):
    """Verify 174 has the same registered instances as 172, not another 534 unique tasks."""
    root = HERE.parent/'codex-174-atlas-molmo-components'
    card = read(root/'card.json',MOLMO)
    spec = read(root/'plan.json')
    tasks = components.index(spec,card['plan'])
    need(keys(spec)==keys(first) and card['complete'] and card['measured']==len(tasks)==534 and
         spec['identity']['policy']!=first['identity']['policy'],'different comparison experiments')
    archived = set()
    for s,pin in card['bindings'].items():
        docs = read(root/'pilot.json') if s=='-1' else json.loads(gzip.decompress((root/f'shard{s}.json.gz').read_bytes()))
        need(sha(encode(docs))==pin,'published 174 evidence drift')
        for d in docs:
            k = d['result']['key']
            need(k in tasks and k not in archived and d['exclusive_at_end'] is True,'unexpected 174 receipt')
            archived.add(k)
    need(archived==tasks.keys(),'missing 174 receipt')
    return keys(spec)


def coverage(first,second,old,legacy,added):
    census = archive.census
    rows = read(archive.INDEX/'graphs.json',old['graph_index'])
    small = {(r['scene'],i,g) for r in rows for i,g in r['smol_single']}
    molmo = second_policy(first)
    prior = legacy | keys(first)
    tbd = prior | keys(second)
    initial = read(historical.HERE/'card.json',REFERENCE)['scores']['coverage']
    need(census.counts(prior)==initial['either'] and small<=legacy and census.counts(small)==old['smol'] and
         len(prior)+len(small)==initial['model_requests'] and keys(second)-prior==added and
         len(keys(second)&prior)==32 and molmo<=prior,'wrong historical overlap')
    universe = {(s,i,g) for s in bank.SCENES for i in range(len(bank.LAYOUTS)) for g in bank.ASSIGNMENTS}
    need(tbd<=universe and census.counts(universe)==old['universe'],'unknown clean graph')
    def summarize(scope):
        return dict(tbd_single=census.counts({x for x in tbd&scope if x[2] in components.ATOMS}),
                    tbd_dual=census.counts({x for x in tbd&scope if x[2] in components.GOALS}),
                    smol=census.counts(small&scope),molmo=census.counts(molmo&scope),
                    either=census.counts(tbd&scope),all_three=census.counts(tbd&small&molmo&scope),
                    model_requests=sum(len(scope&policy) for policy in (small,molmo,tbd)),
                    missing=census.gap(scope,tbd&scope))
    by_room = {room:summarize({x for x in universe if bank.SCENES[x[0]].arena==room}) for room in bank.ARENAS}
    all_counts = summarize(universe)
    need(all_counts['model_requests']==sum(r['model_requests'] for r in by_room.values())==
         initial['model_requests']+len(added)+len(molmo),'duplicate model/request')
    return dict(source172=REFERENCE,source174=MOLMO,previous=initial['either'],universe=old['universe'],
                **all_counts,by_workspace=by_room)


def summarize(rows,budget):
    need(rows,'empty group')
    breadth = p.base.breadth
    flags = [f for _,f,_ in rows]
    rates = {k:breadth.rate([f[k] for f in flags if f[k] is not None]) for k in flags[0]
             if k not in ('progress','full','first')}
    n = len(rows)
    calls = sum(len(d['online']['query_ticks']) for _,_,d in rows)
    need(rates['strict20']['n']==rates['followed']['yes'] and rates['ever_strict']['yes']==rates['lost_by_end']['n']
         and rates['ever_strict']['yes']==rates['strict']['yes']+rates['lost_by_end']['yes'] and
         n*len(range(1,budget+1,12))==calls and all(d['online']['clock']['full']['ticks']==budget for _,_,d in rows),
         'wrong clock or conditional opportunity count')
    return dict(episodes=n,steps=n*budget,policy_calls=calls,events=rates,
                starts=len({(t.scene_id,t.init) for t,_,_ in rows}),
                strict_and_tolerant=sum(f['strict'] and f['tolerant'] for f in flags),
                final_local_histogram=([sum(f['progress']['final_local']==k for f in flags) for k in range(3)]
                                      if budget==560 else None),
                full=breadth.summarize_time([f['full'] for f in flags]),
                first_strict=breadth.summarize_time([f['first'] for f in flags if f['first'] is not None]))


def aggregate(admitted,first,second,old,legacy,components_result):
    need([components_result['by_layer'][k]['sentences'] for k in components.LAYERS]==[144,8,0],
         'response strata changed')
    added = {(t.scene_id,t.init,t.goal) for t,_,_ in admitted.values()}
    need(len(added)==len(admitted)==424,'not the complete measurement')
    result = {}
    for name,budget,count in (('single',280,272),('dual',560,152)):
        rows = [x for _,x in sorted(admitted.items()) if (x[0].goal in components.ATOMS)==(budget==280)]
        need(len(rows)==count,'wrong request duration')
        result[name] = dict(all=summarize(rows,budget),by_workspace={
            w:summarize([x for x in rows if x[0].scene.arena==w],budget) for w in bank.ARENAS})
    census = coverage(first[0],second[0],old,legacy,added)
    paired = transfer.compare(first,second,RESPONSE)
    need(paired['complete'],'incomplete workspace pair')
    for typ,units in (('single',4),('dual',2)):
        groups = [v[typ] for v in paired['scores'].values()]
        need(sum(v['observed_pair_slots'] for v in groups)==90*units and
             sum(v['eligible']+sum(n for why,n in v['excluded'].items() if not why.startswith('missing_'))
                 for v in groups)==75*units,'lost workspace opportunities')
    return dict(**result,coverage=census,component=components_result,paired=paired)


def recount(write=False,folder=None):
    status,admitted = inventory(load())
    second,summary = inputs(admitted)
    need((summary is not None)==status['complete'],'inconsistent completeness')
    if not status['complete']:
        need(not write and folder is None and not (HERE/'card.json').exists(),'missing shard: cannot publish')
        return status
    first,old,legacy = reference()
    status['scores'] = aggregate(admitted,first,second,old,legacy,summary)
    if write:
        save(HERE/'card.json',status)
    if (HERE/'card.json').exists():
        need(encode(read(HERE/'card.json'))==encode(status),'published report drift')
    if folder is not None:
        folder.mkdir()
        for name,(spec,pin,data) in [('first',first),('second',second)]:
            save(folder/(name+'-plan.json'),spec)
            save(folder/(name+'-results.json'),data)
            print(name,pin)
    return status


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write',action='store_true')
    ap.add_argument('--export',type=Path,help='new folder for the public paired-workspace scorer')
    args = ap.parse_args()
    doc = recount(args.write,args.export)
    print('New physical receipts:',doc['measured'],'/',doc['expected'],'| component plan',PANEL)
    if not doc['complete']:
        print('No scores while partitions are missing.')
        raise SystemExit(2)
    scores = doc['scores']
    print('Unique coverage:',scores['coverage']['either'])
    for label in ('single','dual'):
        print('New',label,{m:scores[label]['all']['events'][m] for m in ('strict','tolerant','lost_by_end')})
    for group in scores['paired']['scores'].values():
        for name in ('same_layout','changed_layout'):
            print(group['order'],name,'single strict',group['single'][name]['metrics']['strict'])
