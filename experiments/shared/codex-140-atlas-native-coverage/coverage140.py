"""Count clean native Atlas requests once; audit whether both component controls actually exist."""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
for name in ('codex-120-atlas-evidence-coverage','codex-121-atlas-dual-transfer'):
    sys.path.insert(0,str(HERE.parent/name))
import coverage120 as old
from coverage120 import bank, counts, encode, need, sha, workspaces as single
import card121 as dual

COMPLETE = 'b8ae6595f6ecfbf65c1e97c96b1dca7f6476a71e9eac2f604e7686528b5b46b8'
LAYERS = ('same_graph','same_start','same_reset','same_initial_rgb','same_response_profile')


def start(proof,profile):
    state = proof['cpu'][0]
    views = proof['gpu']
    need(len(views)==2 and views[0]['rgb']==views[1]['rgb'] and
         all(v['trace']==state['trace'] and v['end']==state['end'] for v in views),'inconsistent reset or cameras')
    return dict(reset=(state['trace'],state['end']),rgb=views[0]['rgb'],profile=profile)


def controls(identity):
    base = single.base
    first = base.locked()
    camera = base.camera()
    plan,proof = single.dispatch()
    need(plan['identity']==identity==first['identity'] and plan['budget']==first['plan']['budget']==280,
         'not the same single-goal policy')
    need(single.PROFILES['reference']==dual.RESPONSE,'unknown response layer')
    cells = old.read('card')['cells']
    result = {}
    for item in first['plan']['items']:
        key = item['scene_id'],item['init'],item['goal']
        t = item['init']
        evidence = start({k:camera[k][t] for k in ('cpu','gpu')},single.PROFILES['reference'])
        need(key not in result and item['handover']==evidence['reset'][1],'duplicate original key or changed handover')
        result[key] = evidence
    for j,c in zip(plan['jobs'],cells,strict=True):
        i = j['slot']
        key = j['scene'],j['init'],j['goal']
        need(i==c['slot'] and key[:2]==(c['scene_id'],c['init']) and (key in result)==j['reuse'],'unknown overlap')
        layer = c['layer']
        if j['reuse']:
            need(layer=='AT08s' and start(proof['rows'][i//4],single.PROFILES['reference'])==result[key],
                 'reused proof mismatch')
            continue
        # Only starts with identical cross-platform measurements went to alternate.
        # The shared first trial has no per-session synthetic profile. Never assume one.
        need(layer in single.PROFILES or (i==0 and layer=='shared_first'),'unrecognised layer')
        result[key] = start(proof['rows'][i//4],single.PROFILES.get(layer))
    return result


def match(keys,scene,i,atom,paired):
    graph = any(s==scene and goal==atom for s,_,goal in keys)
    row = keys.get((scene,i,atom))
    if row is None:
        return [graph,False,False,False,False]
    reset = row['reset']==paired['reset']
    images = reset and row['rgb']==paired['rgb']
    profile = (None if row['profile'] is None else row['profile']==paired['profile']) if images else False
    return [graph,True,reset,images,profile]


def inventory(pairs):
    result = {}
    for j,key in enumerate(LAYERS):
        hist = Counter()
        for rows in pairs:
            need(len(rows)==2 and all(len(r)==len(LAYERS) for r in rows),'incomplete components')
            statuses = [r[j] for r in rows]
            need(all(s is None or type(s) is bool for s in statuses),'unknown support status')
            hist['unknown' if None in statuses else ('none','one','both')[sum(statuses)]] += 1
        result[key] = {kind:hist[kind] for kind in ('none','one','both','unknown')}
    return result


def gap(universe,actual):
    need(actual<=universe,'unknown request')
    all_counts,seen = counts(universe),counts(actual)
    # Subtract distinct counts, not counts(universe - actual): goals may have other starts.
    return {k:all_counts[k]-seen[k] for k in seen}


def build():
    initial = old.check()
    measured = dual.check()
    need(measured['complete'] and measured['expected']==measured['measured']==178 and not measured['pending'] and
         sha(encode(measured)+b'\n')==COMPLETE and dual.read(dual.HERE/'card.json',COMPLETE)==measured,'unverified dual panel')
    plan,proof = dual.reference()
    single_data = controls(plan['identity'])
    small = old.request_set(old.smol.inputs()[0]['plan'])
    singles = set(single_data)
    need(counts(small)==initial['clean_native']['smol'] and counts(singles)==initial['clean_native']['tbd'] and
         small<=singles and plan['budget']==560,'historical coverage drift')
    pairs,components = set(),{}
    for j in plan['jobs']:
        if j['pair'] not in proof['pairs']:
            continue
        s,i,g = j['scene'],j['init'],j['goal']
        key = s,i,g
        paired = start(proof['rows'][j['pair']],dual.RESPONSE)
        need(key not in pairs and g in ('ap-br','ar-bp'),'duplicate or invalid dual job')
        pairs.add(key)
        components[key] = [match(single_data,s,i,a,paired) for a in g.split('-')]
    need(len(pairs)==measured['measured'] and not singles & pairs,'wrong measured denominator')
    tbd = singles|pairs
    union = tbd|small
    candidates = {(s,i,g) for s in bank.SCENES for i in range(len(bank.LAYOUTS)) for g in bank.ASSIGNMENTS}
    need(counts(candidates)==initial['candidate'] and union<=candidates,'unknown Atlas request')
    graphs = []
    for s,graph in bank.SCENES.items():
        def which(pool):
            return sorted([i,g] for scene,i,g in pool if scene==s)
        graphs.append(dict(scene=s,workspace=graph.arena,smol_single=which(small),tbd_single=which(singles),
            tbd_dual=[dict(init=i,goal=g,controls=components[s,i,g]) for i,g in which(pairs)]))
    by_room = {}
    for name in bank.ARENAS:
        keys = {k for k in candidates if bank.SCENES[k[0]].arena==name}
        by_room[name] = dict(single=counts(singles&keys),dual=counts(pairs&keys),seen=counts(union&keys),
            missing=gap(keys,union&keys),model_requests=len(small&keys)+len(tbd&keys),
            controls=inventory([components[k] for k in pairs&keys]))
    report = dict(protocol='atlas-native-coverage-140-v1',old=sha(encode(initial)+b'\n'),dual_card=COMPLETE,
        graph_index=sha(encode(graphs)+b'\n'),layers=list(LAYERS),universe=counts(candidates),smol=counts(small),
        tbd_single=counts(singles),tbd_dual=counts(pairs),tbd=counts(tbd),either=counts(union),both=counts(tbd&small),
        model_requests=len(tbd)+len(small),missing=gap(candidates,union),by_workspace=by_room,
        component_controls=inventory(list(components.values())),new_trials=0)
    need(report['model_requests']==initial['clean_native']['unique_model_requests']+len(pairs) and
         sum(v['model_requests'] for v in by_room.values())==report['model_requests'],'unbalanced ledger')
    return report,graphs


def check(export=False):
    card,graphs = build()
    for name,data in [('graphs.json',graphs),('coverage.json',card)]:
        path = HERE/name
        raw = encode(data)+b'\n'
        if export:
            with path.open('xb') as f:
                f.write(raw)
        need(raw==path.read_bytes().replace(b'\r\n',b'\n'),'published inventory mismatch')
    return card


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--export',action='store_true')
    c = check(ap.parse_args().export)
    print('Clean native |',c['either'],'| model-requests',c['model_requests'])
    print('Missing, NOT failures |',c['missing'])
    print('Dual requests | component controls',c['component_controls'])
