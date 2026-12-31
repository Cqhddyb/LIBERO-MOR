"""Rebuild the paired input-only roster. Never decode the 09b outcome rows here."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
sys.path[:0] = [str(HERE.parents[2]/'scripts'), str(SHARED/'codex-146-supervision-exposure')]
import vla_diag_core_exposure as x
from vla_diag_supervision import need, digest, Stage
import coverage146 as c
import dev_home as home
import changes_panel as panel
import external_projection as base

PROJECTION = '78bdfb9f2e45a4d3af8a6a3f3acc982999baa05c543f14edd7a8b1e13c72f5ab'
PRIOR = '003e112a10b7c8bc97048f69b806ebd16228b9db46401fe88d8eb45c1fcabba7'
UPDATES = ('A0D0','A0D1')


def archive():
    raw = (c.SOURCE/'policy_changes.json').read_bytes().replace(b'\r\n',b'\n')
    need(sha256(raw).hexdigest()==PROJECTION, 'changed public projection')
    doc = json.loads(raw,object_pairs_hook=x.gate.strict_object)
    need(doc['schema']=='vla-diag-public-changes-v1' and set(doc['policies'])==set(panel.ARMS)
         and panel.ARMS==('zero',*UPDATES), 'wrong set of policies')
    return doc


def bindings(doc):
    """Manifest positions bind the handovers. Compact outcome row order is irrelevant."""
    uids = {e['episode_id'] for _,_,a,b in x.roster() for e in (a,b)}
    result = {}
    for arm in panel.ARMS:
        entry = doc['policies'][arm]
        source = entry['base']
        meta = source['run']
        _, episodes = base.header(meta,panel.identity(arm))
        starts = source['handover_by_index']
        need(entry['arm']==arm and source['schema']==base.SCHEMA and meta['split']=='core' and
             len(starts)==len(episodes)==560 and all(x.gate.pin(s) for s in starts) and
             x.gate.pin(source['non_timing_ledger_sha256']) and base.v.canonical_json_sha256(
                 [starts,source['non_timing_ledger_sha256'],meta])==source['bindings_sha256'],
             'unverified 09b identity or handovers')
        handovers = {e['episode_id']:s for e,s in zip(episodes,starts,strict=True)}
        need(len(handovers)==560 and uids<=handovers.keys(), 'missing request')
        if arm=='zero':
            common = handovers
        else:
            need(handovers==common, 'different physical starts across checkpoints')
        result[arm] = source['bindings_sha256']
    return {k:common[k] for k in sorted(uids)},result


def membership():
    """Bystander placement is not a camera visibility test."""
    out = {obj:[] for obj in x.OBJECTS}
    for t, name in enumerate(home.DEV):
        path = home.LIB/'bddl_files/libero_object'/('pick_up_the_'+name+'_and_place_it_in_the_basket.bddl')
        text = home.pinned(path,home.PINS[t][0]).decode()
        for obj in x.OBJECTS:
            found = re.findall(r'\(On '+re.escape(obj)+r'_1 (floor_\w+)\)',text)
            need(len(found)<=1,'ambiguous placement')
            if found:
                out[obj].append(t)
    return out


def build():
    geometry,run_pins = bindings(archive())
    previous = c.build()  # 07c safeguards including fit checks, not the outcome panel under study.
    need(digest(previous)==PRIOR and previous==json.loads((c.HERE/'coverage.json').read_bytes()), '146 drift')
    corpus, training, _ = c.inputs()
    demos = c.check_samples(corpus)
    blocks = {tuple(r['key']):r for r in previous['blocks']}
    snapshots = {(r['arm'],r['seed'],s['step']):s for r in training['runs'] for s in r['snapshots']}
    proofs = {}
    results = {}
    for arm in UPDATES:
        key = (arm,60701,1200)
        block,snap = blocks[key],snapshots[key]
        condition = arm[2:]
        identity = panel.identity(arm)['interface']
        need(identity['revision']==snap['weights']==block['weights'] and block['fit_passed'] is False,
             'unmatched weights or fit gate')
        entries = c.replay_schedule(key[1],key[2],condition,snap)
        index = Stage(stage='dev-finetuning-030',weights=block['weights'],complete=True,samples=entries,
                      expected=19200,evidence=digest([c.PINS,key,snap]))
        need(index.pin==block['stage'] and len(entries)==120 and all(n==160 for _,n in entries),
             'not the audited sampler')
        counts = Counter()
        train_starts = []
        for k,(example,n) in zip(c.corpus.assignments(condition),entries,strict=True):
            need(c.example(k)==example and x.gate.pin(demos[k]['handover']), 'training identity mismatch')
            need(c.train.request(k)=='pick up the '+example.target.replace('_',' ')+' and place it in the basket',
                 'training prompt not the expected pick-and-place template')
            counts[example.target] += n
            train_starts.append(demos[k]['handover'])
        need(counts=={name:6400 for name in home.DEV} and set(train_starts).isdisjoint(geometry.values()),
             'handover reuse or wrong balance')
        tr = dict(model=identity['name'],weights=index.weights,stage=index.stage,scope='sampled_action_targets',
                  complete=True,expected=index.n,samples=[dict(example=vars(ex),count=n) for ex,n in entries])
        proof = proofs[arm] = x.prepare(tr,identity,geometry,train_starts)
        screen = x.screen(proof,digest(proof),identity,geometry)
        results[arm] = dict(key=list(key),weights=index.weights,fit_passed=block['fit_passed'],
                            source_index=index.pin,schedule=snap['schedule'],training_handover_overlap=0,
                            positions=dict(counts),screen=screen)
    need(proofs['A0D0']['pairs']==proofs['A0D1']['pairs'], 'different pair assignment across stages')
    return proofs,dict(projection=PROJECTION,coverage=PRIOR,bindings=run_pins,geometry=digest(geometry),
                       training_sources_with_floor_placement=membership(),arms=results,
                       base_initializations=25,pairs_per_checkpoint=50,unique_requests=100,
                       pretraining='unknown',reference='zero',new_rollouts=0,scores=None)


def compare(name, data, publish=False):
    path = HERE/name
    encoded = (json.dumps(data,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode()
    if publish:
        with path.open('xb') as out:
            out.write(encoded)
    need(path.read_bytes().replace(b'\r\n',b'\n')==encoded,'different artifact: '+name)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--publish',action='store_true')
    args = parser.parse_args()
    proofs, result = build()
    for arm,proof in proofs.items():
        compare(arm+'.json',proof,args.publish)
        print(arm,digest(proof),result['arms'][arm]['screen']['counts'])
    compare('eligibility.json',result,args.publish)
    print(digest(result),result['training_sources_with_floor_placement'])
