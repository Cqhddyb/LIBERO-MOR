"""Eligibility only: two credible motion fits, three distinct matched deployment lanes.

Checks historical inputs and fit gates. Never starts a simulator, runs a held-out
policy, reuses the refused evaluation tapes, or writes to the source archives.
"""
import argparse
from collections import Counter
from functools import lru_cache
from itertools import combinations, product
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
S = HERE.parent
sys.path[:0] = [str(S/'codex-339-rua-visual-handover'),str(S/'codex-340-rua-unseen-pair')]
import gate339 as gate
from gate339 import atlas, motor, q, read, encode, pin, require, valid
import screen340 as geometry

BANKS = ('1','2')
SURFACES = ('main','kitchen','study')
KEYS = tuple(product(SURFACES,(0,2),(3,4,5,6)))
PROOF = '1ac10c2b871444235c692b733da6642cee8c5784d9add1512e9d4863c6e5bfdd'


def select(pairs):
    require(len(pairs)==len(KEYS) and all((p['surface'],p['layout'],p['companion'])==item and p['index']==i
            and set(p['sides'])==set(BANKS) for i,(item,p) in enumerate(zip(KEYS,pairs))), 'changed strata')
    pool = [p for p in pairs if all(not trial['exclude'] for trial in p['sides'].values())]
    candidates = []
    for triple in combinations(pool,3):
        rooms = {r['surface'] for r in triple}
        companions = {r['companion'] for r in triple}
        if len(rooms)>=2 and {r['layout'] for r in triple}=={0,2}:
            candidates.append((-len(rooms),-len(companions),[r['index'] for r in triple]))
    return dict(valid_pairs=len(pool),feasible_triples=len(candidates),
                selected=min(candidates)[2] if candidates else [])


@lru_cache(maxsize=1)
def controls():
    archive = gate.load(gate.HERE/'motor-gate-physical.json.gz')
    card = gate.verify(archive,PROOF)
    require(encode(card)==encode(read(gate.HERE/'motor-gate-card.json')) and card['passed']==4 and
            card['eligible'] is True and card['held_out_score'] is None, 'failed fit-side control')
    fits = gate.banks()
    vision = q.frozen()
    observed = {k:q.schedule()[k] for k in q.train.TRAIN}
    seen = {w:sum(atlas.TARGETS[int(w)] in atlas.SCENES[v['scene']].objects[:2]
                  for v in observed.values()) for w in BANKS}
    source = motor.design()
    require(set(fits)==set(BANKS) and all(seen.values()) and len(observed)==6 and
            all(s['scene'].startswith('living--') for s in observed.values()), 'uncontrolled exposure')
    for who in BANKS:
        other = atlas.TARGETS[3-int(who)]
        for goal, entry in source['donors'][who].items():
            scene = atlas.SCENES[entry['scene']]
            require(scene.arena=='living' and scene.a==atlas.TARGETS[int(who)] and other not in scene.objects and
                    fits[who][goal]['source']==entry['key'], 'mixed motor supervision')
    return dict(gate=PROOF,motor=gate.FIT,motor_plan=gate.PLAN,vision=q.FIT,centers=vision['model'],
                seen_visual_frames=seen,training_checks=card['passed'])


def excluded_history():
    requests = list(motor.design()['requests'].values()) + list(q.schedule().values())
    # Both the earlier hand-back tests and their donors used the living-room surface.
    earlier = q.roster.screen()
    requests.extend(dict(scene=r['scene_id'],request=r['request_id'],seed=r['seed'])
                    for r in earlier['requests'].values())
    require(all(atlas.SCENES[v['scene']].arena=='living' for v in requests), 'earlier workspace changed')
    return {v['request'] for v in requests},{v['seed'] for v in requests}


def side(scene, layout, resets, faces, summary, old):
    meta, _ = scene.compile(layout,'ap')
    name = meta['start_id']
    states, face = resets[name]['branches'],faces[name]
    require(len(states)==2 and all(valid(states[0][k]) and states[0][k]==states[1][k] for k in ('trace','end')),
            'missing or different reset trace')
    valid_reset = all(not any(b[k] for k in ('moving','off_surface','contact','true_predicates')) and
                      0 <= b['mm'] <= 5 and 0 <= b['degrees'] <= 5 for b in states)
    failures = [] if valid_reset else ['prior']
    if 'exception' in face:
        require(set(face)=={'start_id','exception'}, 'malformed failure')
        failures.append('exception')
    else:
        require(all(states[0][k]==face[k] for k in ('trace','end')), 'geometry not bound to reset')
        failures.extend(geometry.geometry(face,scene.objects))
    require(failures==summary['failures'].get(name,[]) and
            (not failures)==(layout in summary['screened_indices'][scene.id]), 'disagrees with original screen')
    reasons = failures.copy()
    if valid_reset and not q.roster.eligible(states):
        reasons.append('unequal_branches')
    if meta['request_id'] in old[0] or meta['seed'] in old[1]:
        reasons.append('reuse')
    return dict(scene=scene.id,layout=layout,goal='ap',seed=meta['seed'],request=meta['request_id'],
                bddl=meta['bddl_sha256'],instruction=pin(meta['instruction']),start=name,
                state=pin(states[0]),view=pin(face),exclude=reasons)


def build():
    fixed = controls()
    old = excluded_history()
    data = geometry.sources()
    resets = geometry.index(data['reset']['rows']+data['census']['new_pairs'])
    faces = geometry.index(data['sightlines']['rows'])
    summary = data['sightlines']['summary']
    pairs = []
    for index,(room, layout, companion) in enumerate(KEYS):
        sides = {w:side(atlas.Scene(room,atlas.TARGETS[int(w)],atlas.TARGETS[companion]),layout,
                        resets,faces,summary,old) for w in BANKS}
        pairs.append(dict(index=index,surface=room,layout=layout,companion=companion,sides=sides))
    rows = [entry for pair in pairs for entry in pair['sides'].values()]
    require(len({v['request'] for v in rows})==len({v['start'] for v in rows})==48,'duplicate candidate')
    picks = select(pairs)
    chosen = [r for k in picks['selected'] for r in pairs[k]['sides'].values()]
    require(len({r['seed'] for r in chosen})==len(chosen), 'selected seeds overlap')
    return dict(schema='concurrent-motor-selection-v1',history=q.roster.SOURCES,controls=fixed,candidates=pairs,
                exclusions=dict(Counter(k for r in rows for k in r['exclude'])),**picks,
                requests=len(chosen),simulation_issued=False,participant_score=None)


def local_check(roots, images):
    """Check private calibration inputs without publishing weights, frames, or local paths."""
    require(len(roots)==len(set(p.resolve() for p in roots))>0, 'ambiguous motion roots')
    saved = gate.banks()
    for who in BANKS:
        _,record = motor.parameters(who,roots)
        require(encode(record)==encode(saved[who]), 'motor bank differs')
    centers = q.learner(images).fingerprint()
    require(centers==controls()['centers'], 'wrong visual model')
    return dict(banks=pin(saved),centers=centers,examples=4,images=6)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write',action='store_true')
    ap.add_argument('--motions',nargs='+',type=Path)
    ap.add_argument('--images',type=Path)
    args = ap.parse_args()
    require(bool(args.motions)==bool(args.images), 'incomplete calibration arguments')
    report = build()
    store = HERE/'transfer-screen.json'
    if args.write:
        with store.open('xb') as stream:
            stream.write(encode(report)+b'\n')
    require(encode(report)==encode(read(store)), 'changed selection')
    print('public qualification',pin(report))
    print({k:v for k,v in report.items() if k not in ('history','candidates')})
    for i in report['selected']:
        print('pair',i,KEYS[i])
    if args.motions:
        print('private input match',local_check(args.motions,args.images))
