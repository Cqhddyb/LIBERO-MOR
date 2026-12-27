"""Recount controls, compute clean coverage once and join the 89 verified sets of six."""
from __future__ import annotations

import argparse
from pathlib import Path

from inputs172 import EXAMPLE, PANEL, census, components, example, inputs
from plan172 import COVERAGE, HERE, INDEX, RESPONSE, bank, base, branch, check, encode, locked, need, read, save, sha
from receipts172 import events, load


def clean_coverage(old,prior,new):
    graph_rows = read(INDEX/'graphs.json',old['graph_index'])
    small = {(r['scene'],i,g) for r in graph_rows for i,g in r['smol_single']}
    dual = {(r['scene'],d['init'],d['goal']) for r in graph_rows for d in r['tbd_dual']}
    need(small<=prior and census.counts(small)==old['smol'] and census.counts(prior)==old['tbd_single'] and
         census.counts(dual)==old['tbd_dual'] and census.counts(prior|dual)==old['either'] and
         new.isdisjoint(prior|dual) and len(new)==316,'clean overlap mismatch')
    candidates = {(s,i,g) for s in bank.SCENES for i in range(len(bank.LAYOUTS)) for g in bank.ASSIGNMENTS}
    need(census.counts(candidates)==old['universe'],'parser coverage drift')
    single = prior|new
    either = single|dual|small
    def summary(scope):
        return dict(tbd_single=census.counts(single&scope),tbd_dual=census.counts(dual&scope),
                    either=census.counts(either&scope),both=census.counts(small&scope),
                    model_requests=len(either&scope)+len(small&scope),missing=census.gap(scope,either&scope))
    total = summary(candidates)
    by_room = {room:summary({x for x in candidates if bank.SCENES[x[0]].arena==room}) for room in bank.ARENAS}
    need(either<=candidates and sum(r['model_requests'] for r in by_room.values())==total['model_requests']==
         old['model_requests']+len(new), 'wrong count of model requests')
    return dict(previous=COVERAGE,**total,by_workspace=by_room)


def summarize(items):
    rows = [value for _,value in items]
    episodes = len(rows)
    rates = {k:base.breadth.rate([r[k] for r in rows if r[k] is not None]) for k in rows[0]
             if k not in ('full','first')}
    need(rates['strict20']['n']==rates['followed']['yes'] and rates['lost_by_end']['n']==rates['ever_strict']['yes'] and
         rates['strict']['yes']+rates['lost_by_end']['yes']==rates['ever_strict']['yes'], 'wrong follow-up counts')
    return dict(episodes=episodes,steps=episodes*base.TICKS,policy_calls=episodes*24,events=rates,
                starts=len({j['start'] for j,_ in items}),
                full=base.breadth.summarize_time([r['full'] for r in rows]),
                first_strict=base.breadth.summarize_time([r['first'] for r in rows if r['first'] is not None]))


def aggregate(docs,comparison,old,prior):
    plan = locked()[0]
    rows, new = [], set()
    for i in sorted(docs):
        trial,j,_ = branch(i)
        flags = check(i,docs[i])
        flags.update(events(trial,docs[i]['result']))
        rows.append((j,flags))
        new.add((j['scene'],j['init'],j['goal']))
    need(len(rows)==len(plan['jobs'])==len(new)==316 and comparison['complete'],'incomplete measurements')
    by_workspace = {w:summarize([(j,r) for j,r in rows if bank.SCENES[j['scene']].arena==w]) for w in bank.ARENAS}
    result = comparison['scores']
    sentences = result['sentences']
    new_keys = {(j['scene'],j['init'],j['dual_key']) for j,_ in rows}
    new_starts = {(s,i) for s,i,_ in new_keys}
    fresh, historical = [],[]
    for row in sentences:
        (fresh if (row['scene'],row['init']) in new_starts else historical).append(row)
    need(len(new_starts)==79 and len(new_keys)==len(fresh)==158 and len(historical)==20 and
         all(r['layer']=='matched' for r in fresh) and len(sentences)==178,
         'new requests do not cover the missing controls')
    layers = result['by_layer']
    need([layers[k]['sentences'] for k in components.LAYERS]==[162,15,1], 'wrong response strata')
    sources = dict(fresh=components.strata(fresh),historical=components.strata(historical))
    return dict(new_singles=dict(all=summarize(rows),by_workspace=by_workspace),
                coverage=clean_coverage(old,prior,new),comparison=dict(**result,by_control_source=sources))


def export(folder,spec,data):
    folder.mkdir()
    save(folder/'plan.json',spec)
    save(folder/'results.json',data)
    print('Component plan SHA-256:',components.digest(spec))


def recount(write=False,folder=None):
    status,docs = load()
    spec,data,old,prior = inputs(docs)
    compared = components.score(spec,PANEL,data)
    need(compared['expected']==534 and compared['measured']==status['measured']+218 and
         compared['complete'] is status['complete'] and
         set(compared['missing'])=={locked()[0]['jobs'][i]['key'] for i in status['pending']}, 'dual join drift')
    status.update(schema='atlas-component-controls-172-v1',profile=RESPONSE,component_plan=PANEL,
                  component_requests=compared['measured'],dual_evidence=census.COMPLETE,prior=COVERAGE)
    if status['complete']:
        status['scores'] = aggregate(docs,compared,old,prior)
    path = HERE/'card.json'
    if write:
        need(status['complete'],'no final card while pending')
        save(path,status)
    if path.exists():
        need(encode(status)==encode(read(path)),'published card mismatch')
    if folder is not None:
        need(status['complete'],'incomplete export')
        export(folder,spec,data)
    return status


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write',action='store_true')
    group = ap.add_mutually_exclusive_group()
    group.add_argument('--example',type=Path,help='export the first complete set of six, not a benchmark score')
    group.add_argument('--export',type=Path,help='export the complete 534-request scorer inputs')
    args = ap.parse_args()
    if args.example is not None:
        need(not args.write,'example cannot publish results')
        plan,data = example()
        need(components.score(plan,EXAMPLE,data)['complete'],'incomplete example')
        export(args.example,plan,data)
        raise SystemExit(0)
    card = recount(args.write,args.export)
    print('New single controls:',card['measured'],'/',card['expected'],'| Combined panel:',card['component_requests'],'/ 534')
    if not card['complete']:
        print('Missing controls are not failures. No total or rank.')
        raise SystemExit(2)
    scores = card['scores']
    print('Coverage:',scores['coverage']['either'])
    for name,group in [('all',scores['new_singles']['all']),*scores['new_singles']['by_workspace'].items()]:
        print(name,group['episodes'],'new:',{k:group['events'][k]['yes'] for k in ('strict','tolerant','first_pass')})
    for name,group in scores['comparison']['by_layer'].items():
        print(name,group['sentences'],'dual:',[(b['single_passes'],b['joint_pass']) for b in group['strata']['strict']])
