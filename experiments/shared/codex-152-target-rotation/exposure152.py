"""Rebuild pre-evaluation commitments from sampled inputs and reset packets, not outcomes."""
from __future__ import annotations

import argparse
from collections import Counter
from functools import lru_cache
from pathlib import Path

import protocol152 as p
import receipts152 as receipts
from protocol152 import DEV, PAIRS, LAYOUTS, HERE, require, digest
from dev_visibility import baseline
from factor_eval_spec import val_keys
from smolvla_external import RESET_SEED
import vla_diag_sampled_visibility as gate
import vla_diag_target_pairs as pair
from vla_diag_supervision import Example

TRAINING = '8d9907914dbb9bdd2dca181a5faa73cc253d1f10a6fbf6b9cb2074dd68958050'
ELIGIBLE = HERE/'eligibility.json'


def example(key):
    t,i,layout,letter = key
    require(t in range(3) and 20<=i<50 and layout in LAYOUTS and letter in ('A','B'),'unknown key')
    return vars(Example(str(t),str(i),'pick-place-basket',DEV[t if letter=='A' else PAIRS[t]],layout))


@lru_cache(maxsize=1)
def packets():
    refs = baseline()
    return {k:refs[k[0],k[1]][LAYOUTS.index(k[2])]['AB'.index(k[3])][:4] for k in val_keys()}


def contrast(h,run,keys,stream):
    identity = dict(model='SmolVLA-LIBERO-A0',weights=run['snapshot'],stage=f'{p.VERSION}-hold-{h}')
    counts = Counter(i for i,t in stream)
    samples = [dict(example=example(key),count=counts[i]) for i,key in enumerate(keys)]
    training = dict(**identity,scope='sampled_action_targets',expected=p.N,complete=True,samples=samples)
    requests,pairs = [],[]
    for key,ref in packets().items():
        t,i,layout,letter = key
        if h not in (t,PAIRS[t]):
            continue
        name = f'{t}-{i}-{layout}'
        requests.append(dict(**identity,**example(key),id=f'{name}-{letter}',condition_hidden=True,
                             seed=RESET_SEED,control_hz=20,ticks=p.corpus.HORIZON,geometry_sha256=digest(ref)))
        if example(key)['target']==DEV[h]:
            other = 'A' if letter=='B' else 'B'
            ctrl = (t,i,layout,other)
            require(ref==packets()[ctrl],'not the same handover, views and state')
            pairs.append(dict(id=name,control=f'{name}-{other}',candidate=f'{name}-{letter}',
                              control_target=example(ctrl)['target'],candidate_target=DEV[h]))
    return dict(schema=pair.VERSION,training=training,requests=requests,pairs=pairs)


def evidence(h,run):
    p.verify_training(run,h,receipts.gates()[h])
    require(p.build(h)==p.spec(h),'training observer inventory changed')
    keys = p.pool.selected(h)
    stream = p.positions(h)
    require(digest(stream)==run['schedule'],'optimizer ordering')
    views = []
    for ordinal,front,wrist in run['views']:
        ix,frame = stream[ordinal]
        key = keys[ix]
        t = key[0]
        require(frame==0,'not a first-frame witness')
        _,ref,_,pixels = p.evidence()[key]
        for j,actual in enumerate((front,wrist)):
            names = (DEV[t],DEV[PAIRS[t]])
            views.append(dict(ordinal=ordinal,example=digest(example(key)),frame=frame,camera=p.CAMERAS[j],
                              sensor=ref[j+1],policy_input=actual,active=True,area=256*256,
                              pixels=dict(zip(names,pixels[j],strict=True))))
    return dict(schema=gate.VERSION,contrast=contrast(h,run,keys,stream),positions=stream,views=views)


def summarize(h,data):
    pin = digest(data)
    contrast_pin = digest(data['contrast'])
    supervision = pair.audit(data['contrast'],contrast_pin)
    seen = gate.audit(data,pin)
    require(supervision['eligible']==seen['stage_eligible']==seen['visible_pairs']==len(seen['pairs'])==40
            and seen['witnessed_positions']==80 and seen['all_positions']==p.N and len(data['views'])==160,
            'incomplete contrasts or witness stream')
    checks = [r['training_starts_with_both'] for r in seen['pairs'].values()]
    def both(camera):
        return sum(r['camera']==camera and DEV[h] in r['pixels'] and min(r['pixels'].values())>0
                   and r['active'] for r in data['views'])
    co = [both(c) for c in p.CAMERAS]
    require(co[0]==40 and min(checks)>0,'missing front witnesses')
    return dict(identity=seen['identity'],contrast=contrast_pin,visibility=pin,index=seen['index'],
                co_visible_front_wrist=co,eligible=40,paired_training_starts_range=[min(checks),max(checks)],
                validation_pairs=digest(data['contrast']['pairs']))


def build():
    runs = p.read(HERE/'training.json')
    require(digest(runs)==TRAINING,'unrecognized training receipts')
    summary = receipts.verify(runs)
    inputs = [evidence(i,r) for i,r in enumerate(runs)]
    proof = dict(schema='target-rotation-eligibility-v1',training=TRAINING,arms=summary,
                 pairs=[summarize(h,x) for h,x in enumerate(inputs)],outcomes=0,
                 outside_stage='unknown',recognition_claim_allowed=False)
    return proof,inputs


def check():
    proof,inputs = build()
    require(proof==p.read(ELIGIBLE),'changed eligibility binding')
    return proof,inputs


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--export',type=Path,help='Create a new directory for standalone visibility and target audits')
    args = ap.parse_args()
    doc,inputs = check()
    print(digest(doc))
    if args.export:
        args.export.mkdir()
        for h,x in enumerate(inputs):
            p.write(args.export/f'visibility{h}.json',x)
            p.write(args.export/f'contrast{h}.json',x['contrast'])
