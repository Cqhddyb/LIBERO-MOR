"""Reconstruct opposite outcomes without using model names to select individual successes."""
from __future__ import annotations

from collections import Counter, defaultdict
from functools import lru_cache
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-182-atlas-molmo-workspaces'))
import plan182 as molmo
import plan177 as tbd
from plan177 import admission, bank, base, encode, need, read, save, sha

PINS = {'tbd':'1521a94844d1890a02d4eb6b5403b84bd26a9edbb3dd50874a6e7ed5ba532423',
        'molmo':'b2dad1954c536fcce5068d60ef0bf90070c3373d3ab05e89d27e3f153a0d9618'}
ATOMS = bank.ASSIGNMENTS[:4]


def verdict(goal, physical):
    window = physical['endpoint']['window'][ATOMS.index(goal)]
    terminal = physical['process']['terminal']
    need(len(window)==10 and set(window)<=set('0123'), 'missing per-tick placement')
    if terminal['strict'] and window=='3'*10:
        return 'positive'
    if terminal['strict_first'] is None and not terminal['strict'] and set(window)<=set('02'):
        return 'negative'
    return 'other'


def branch(source, slot):
    if source == 'tbd':
        t,j,proof = tbd.branch(slot)
        return t,proof,j['key']
    need(source == 'molmo', 'unknown source')
    t,_,_,proof,key = molmo.branch(slot)
    return t,proof,key


@lru_cache(None)
def catalog(source):
    p = {'tbd':tbd,'molmo':molmo}[source]
    card = read(p.HERE/'card.json',PINS[source])
    need(card['complete'] and not card['pending'] and len(card['bindings'])==9,'incomplete source panel')
    rows = {}
    for s in range(-1,8):
        docs = read(p.HERE/'pilot.json') if s<0 else json.loads(gzip.decompress((p.HERE/f'shard{s}.json.gz').read_bytes()))
        need(sha(encode(docs))==card['bindings'][str(s)], 'unbound source shard')
        for i,d in zip(p.slots(s),docs,strict=True):
            t,proof,key = branch(source,i)
            if t.goal not in ATOMS:
                continue
            p.check(i,d)
            ref = t.scene_id,t.init,t.goal
            r = d['result']
            need(ref not in rows and r['key']==key, 'duplicate motion')
            x = r['physical']
            rows[ref] = (proof,dict(slot=i,source=source,key=key,receipt=r['replay'],
                          commands=x['commands_sha256'],end=x['end'],states=x['states_sha256'],
                          label=verdict(t.goal,x)))
    return rows


def schedule():
    left,right = catalog('tbd'),catalog('molmo')
    need(len(left)==272 and len(right)==304 and left.keys()<=right.keys(),'wrong parent populations')
    counts = Counter()
    strata = defaultdict(list)
    for ref,(proof,a) in left.items():
        scene,i,goal = ref
        other,b = right[ref]
        need(encode(other)==encode(proof) and a['key']!=b['key'], 'different handover or reused worker')
        room = bank.SCENES[scene].arena
        counts[a['label']+'__'+b['label']] += 1
        if {a['label'],b['label']} != {'positive','negative'}:
            continue
        winner = a['source'] if a['label']=='positive' else b['source']
        key = sha(encode(['return-192',scene,i,goal]))
        strata[room,winner].append(dict(id=key,scene=scene,init=i,goal=goal,proof=sha(encode(proof)),motions=[a,b]))
    selected,flow = [],{}
    for room in bank.ARENAS:
        cells = {}
        for winner in PINS:
            pool = sorted(strata[room,winner],key=lambda j:j['id'])
            first = {}
            for j in pool:
                first.setdefault((j['scene'],j['init']),j)
            cells[winner] = list(first.values())[:4]
            flow[room+'--'+winner] = dict(eligible=len(pool),duplicate_start=len(pool)-len(first),
                                        beyond_cap=max(0,len(first)-4),selected=len(cells[winner]))
        balanced = min(map(len,cells.values()))
        for winner,jobs in cells.items():
            selected.extend(dict(j,matched_origin=k<balanced) for k,j in enumerate(jobs))
    need(selected and len({m['key'] for j in selected for m in j['motions']})==2*len(selected), 'motion reused')
    return dict(schema='rua-learned-return-check-v1',cards=PINS,paired=len(left),molmo_without_new_tbd=len(right)-len(left),
                tbd_by_molmo=dict(counts),strata=flow,unique_starts=len({j['proof'] for j in selected}),pairs=selected)


@lru_cache(None)
def locked():
    plan = read(HERE/'plan.json')
    need(encode(plan)==encode(schedule()), 'wrong return pairs')
    return plan,sha(encode(plan))


def task(i):
    pairs = locked()[0]['pairs']
    need(type(i) is int and 0<=i<2*len(pairs), 'unknown return')
    pair = pairs[i//2]
    m = pair['motions'][i%2]
    t,proof,key = branch(m['source'],m['slot'])
    need(key==m['key'] and sha(encode(proof))==pair['proof'] and (t.scene_id,t.init,t.goal)==
         (pair['scene'],pair['init'],pair['goal']), 'wrong source')
    return t,proof,m


if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        save(HERE/'plan.json',schedule())
    d,pin = locked()
    print(pin,len(d['pairs']),d['unique_starts'],d['tbd_by_molmo'])
    for k,v in d['strata'].items():
        print(k,v)
