"""Recount corrected orders and unresolved choices on separate physical denominators."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from language108 import (HERE, KINDS, PARTS, PROTOCOL, check, commands, core, encode, gate,
                         jobs, locked, need, paired, read, references, save, sha, store, trial)
import audit as matched


def validate(part,rows):
    for row,job in zip(rows,jobs(part),strict=True):
        check(row,job)
    if part=='development':
        gate(rows)
    paired(rows)
    return rows


def export(part,directory):
    if part=='other_starts':
        validate('development',read(HERE/'development.json.gz'))
    rows = validate(part,[read(directory/f'{i:02d}.json.gz') for i in PARTS[part]])
    need(not any(s in encode(rows) for s in (b'/home/',b'/data/',b'\\\\',b'http:',b'https:')), 'private data')
    store(HERE/(part+'.json.gz'),rows)


def delta(a,b):
    indices = np.nonzero(np.any(commands(a)!=commands(b),axis=1))[0]
    return int(indices[0]+1) if len(indices) else None


def corrections(rows,controls):
    items = []
    old = []
    for r in rows:
        j = r['job']
        req = trial(j).language
        index = j['reference_index']
        ref = references()[index][1]
        need(not req.ambiguous and ref['key']==controls[index]['key']==j['reference_key'],'bad clean comparison')
        old.append(ref)
        items.append(dict(init=j['init'],goal=j['anchor'],original=req.competitors[0],
                    first_change=delta(controls[index]['actions'],r['actions']),
                    clean=matched.outcome(ref),perturbed=matched.outcome(r),
                    clean_supported=req.score(ref['physical']['endpoint']['supported'])['status'],
                    corrected_supported=r['physical']['endpoint']['language']['status']))
    effects = {key:matched.table([i['clean'][key] for i in items],[i['perturbed'][key] for i in items])
               for key in ('strict','tolerant','grasp','ever_strict','other_run3')}
    return dict(episodes=len(rows),clean=matched.outcomes(old),perturbed=matched.outcomes(rows),effects=effects,
                first_chunk_changed=matched.ratio(sum(i['first_change'] is not None and i['first_change']<=12
                                                      for i in items),len(items)),
                supported={name:dict(Counter(i[name] for i in items)) for name in ('clean_supported','corrected_supported')},
                items=items)


def selection(row):
    j = row['job']
    endpoint = row['physical']['endpoint']
    labels = endpoint['language']
    need(labels['ambiguous'] and labels['determinate_goal_met'] is None,'ambiguous score leaked')
    allowed = [k for k in j['order'] if endpoint['supported'][k]]
    need(len(allowed)==labels['completed_allowed'],'incorrect allowed choice')
    return allowed


def order_response(order,a,b):
    need(len(order)==len(set(order))==2 and set(a+b)<=set(order),'out of set')
    if len(a)!=1 or len(b)!=1:
        return 'no_unique_pair'
    if a==b:
        return 'same_choice'
    return 'first_both' if a[0]==order[0] else 'last_both'


def choices(rows):
    pairs = defaultdict(list)
    counts = Counter()
    for r in rows:
        j = r['job']
        pairs[j['init'],tuple(j['allowed'])].append(r)
        counts[len(selection(r))] += 1
    items = []
    for (init,allowed),group in pairs.items():
        a,b = group
        order = a['job']['order']
        need(order==b['job']['order'][::-1] and a['job']['reference_key']==b['job']['reference_key'] and
             a['calls'][0]['observation']==b['calls'][0]['observation'],'different scene or unmatched reversal')
        x,y = selection(a),selection(b)
        items.append(dict(init=init,allowed=list(allowed),order=order,forward=x,reverse=y,
                          response=order_response(order,x,y),first_change=delta(a['actions'],b['actions'])))
    bins = Counter(i['response'] for i in items)
    n = len(items)-bins['no_unique_pair']
    return dict(episodes=len(rows),compatible=matched.ratio(counts[1]+counts[2],len(rows)),
                none=counts[0],one=counts[1],both=counts[2],unique_pairs=matched.ratio(n,len(items)),
                same=matched.ratio(bins['same_choice'],n),first_both=matched.ratio(bins['first_both'],n),
                last_both=matched.ratio(bins['last_both'],n),
                first_chunk_changed=matched.ratio(sum(i['first_change'] is not None and i['first_change']<=12
                                                      for i in items),len(items)),items=items)


def groups(rows,controls):
    return {mode:(corrections(sub,controls) if mode.startswith('correct_') else choices(sub))
            for mode in KINDS for sub in [[r for r in rows if r['job']['mode']==mode]]}


def summary(dev_only=False):
    sources,panels,all_rows = {},{},[]
    controls = core.control_ledger()['rows']
    for part in PARTS:
        if part=='other_starts' and dev_only:
            continue
        path = HERE/(part+'.json.gz')
        sources[part] = sha(path.read_bytes())
        rows = validate(part,read(path))
        panels[part] = groups(rows,controls)
        all_rows.extend(rows)
    if not dev_only:
        panels['combined'] = groups(all_rows,controls)
    return dict(protocol=PROTOCOL,complete=not dev_only,sources=sources,plan=sha(encode(locked())),
                scenes=1,layouts=len({r['job']['init'] for r in all_rows}),new_cpu_replays=len(all_rows),
                reused_controls=len({r['job']['reference_key'] for r in all_rows}),
                new_lockstep_cost=matched.costs(all_rows),panels=panels)


def recount(dev_only=False,*,write=False):
    doc = summary(dev_only)
    path = HERE/('development_card.json' if dev_only else 'card.json')
    if write:
        save(path,doc)
    need(path.read_bytes().replace(b'\r\n',b'\n')==encode(doc)+b'\n','changed language card')
    return doc


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--dev',action='store_true')
    ap.add_argument('--export',type=Path)
    args = ap.parse_args()
    if args.export:
        export('development' if args.dev else 'other_starts',args.export)
    doc = recount(args.dev,write=bool(args.export))
    print(doc['sources'],doc['new_lockstep_cost'])
    for mode,p in doc['panels']['development' if args.dev else 'combined'].items():
        print(mode,p['first_chunk_changed'])
        if 'effects' in p:
            print(p['effects']['strict'],p['effects']['tolerant'],p['supported'])
        else:
            print({k:v for k,v in p.items() if k!='items'})
