"""Join all 50 Object instruction pairs to an authenticated stage-specific target ledger.

This is an evaluator-side diagnostic, not a pretraining novelty claim. The training
stage must be audited independently; never estimate exposure from evaluation results.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vla_diag_target_pairs as gate
from vla_diag_supervision import digest, need, Example, Stage
from vla_diag_core_overlap import manifest

SCHEMA = 'core-stage-targets-v1'
ACTION = 'pick-place-basket'
SOURCES = (1, 3, 4, 5, 6)
OBJECTS = ('alphabet_soup','bbq_sauce','butter','chocolate_pudding','cream_cheese','ketchup','milk')
LAYOUTS = {'original': ('s0','C2_rebind'), 'swapped': ('C1_spatial','C1C2_swapped_B')}
MIXED = 'held_out_as_stage_target'
NEITHER = 'neither_supervised'


def target(ep):
    obj, = ep['primary_targets']
    name = obj.removesuffix('_1')
    need(obj == name+'_1' and name in OBJECTS and ep['allowed_receivers'] == ['basket_1'] and
         ep['instruction'] == 'Pick the '+name.replace('_',' ')+' and place it in the basket' and
         ep['goal_predicates'] == [['in',obj,'basket_1_contain_region']], 'target or template drift')
    return name


def roster():
    """Manifest eligibility only. A request ID is not a physical-state digest."""
    by_key = {}
    for e in manifest():
        if e['suite'] != 'libero_object' or e['probe'] not in sum(LAYOUTS.values(), ()):
            continue
        s, i = e['suite_task_index'], e['init_index']
        k = s, i, e['probe']
        need(s in SOURCES and i in range(5) and k not in by_key, 'unregistered Object slot')
        by_key[k] = e
    need(len(by_key)==100, 'incomplete quartets')
    out = []
    for s in SOURCES:
        for i in range(5):
            original = None
            for layout, probes in LAYOUTS.items():
                a,b = (by_key[s,i,p] for p in probes)
                names = target(a),target(b)
                need(names[0] == OBJECTS[s] and names[0] != names[1] and
                     all(a[k]==b[k] for k in ('seed','max_steps','pair_group_id','task_uid','c1_objects','c1_mode')),
                     'a request changed more than its target')
                if layout=='original':
                    need(a['c1_mode'] is None and not a['c1_objects'], 'unexpected initial layout')
                    original = names
                else:
                    need(names == original and a['c1_mode']=='xy_swap' and
                         a['c1_objects']==[n+'_1' for n in names], 'different swap')
                out.append((f'{s}-{i}-{layout}',layout,a,b))
    return out


def stage_index(training):
    """Narrow vocabulary: never treat an alias or an instance suffix as a new target."""
    need(training['scope']=='sampled_action_targets' and training['complete'] is True, 'incomplete sampler')
    samples = []
    for row in training['samples']:
        ex = Example(**row['example'])
        need(ex.target in OBJECTS and ex.template==ACTION and ex.source in {str(i) for i in range(7)}
             and ex.start in {str(i) for i in range(50)} and ex.layout in LAYOUTS, 'noncanonical stage vocabulary')
        samples.append((ex,row['count']))
    return Stage(stage=training['stage'],weights=training['weights'],evidence=digest(training),
                 complete=True,samples=samples,expected=training['expected'])


def enrollment(training, adapter, geometry):
    """Build in fixed order from organizer metadata, before attaching any outcomes."""
    expected = {e['episode_id'] for _,_,a,b in roster() for e in (a,b)}
    need(set(geometry)==expected and len(expected)==100, 'missing or extra handovers')
    need(len(set(geometry.values()))==50, 'a physical start was reused across pairs')
    stage = stage_index(training)
    need(gate.pin(adapter['revision']) and training['model']==adapter['name'] and training['weights']==adapter['revision'] and
         adapter['uses_language'] is True, 'worker is not the supervised checkpoint or does not use language')
    identity = {k:training[k] for k in gate.IDENTITY}
    requests, pairs = [], []
    for pair, layout, a, b in roster():
        rows = []
        for e in (a,b):
            uid = e['episode_id']
            row = dict(**identity, id=uid, source=str(e['suite_task_index']), start=str(e['init_index']),
                       layout=layout, template=ACTION, target=target(e), geometry_sha256=geometry[uid],
                       seed=e['seed'], ticks=e['max_steps'], control_hz=20, condition_hidden=True)
            ex = Example(**{k:row[k] for k in Example.__annotations__})
            status = stage.lookup(ex,weights=training['weights'])
            need(status['source_start']['status']=='absent_in_stage', 'training start reused')
            requests.append(row)
            rows.append((row,status['target']['count']))
        # The supervised target can be A or B. If status is tied, keep A,B for the separate control.
        if rows[0][1]==0 and rows[1][1]>0:
            rows.reverse()
        (left,_),(right,_) = rows
        need(left['geometry_sha256']==right['geometry_sha256'], 'different physical handovers')
        pairs.append(dict(id=pair,control=left['id'],candidate=right['id'],
                          control_target=left['target'],candidate_target=right['target']))
    doc = dict(schema=gate.VERSION,training=training,requests=requests,pairs=pairs)
    gate.audit(doc,digest(doc))
    return doc


def screen(doc, pin, adapter, geometry):
    audit = gate.audit(doc,pin)
    need(digest(enrollment(doc['training'],adapter,geometry))==pin, 'different assignment or exposure')
    statuses = {}
    for key, entry in audit['pairs'].items():
        signature = tuple(entry['target_status'])
        status = {('observed','absent_in_stage'):MIXED, ('observed','observed'):'both_supervised',
                  ('absent_in_stage','absent_in_stage'):NEITHER}.get(signature)
        need(status and (status==MIXED)==(entry['status']==MIXED) and entry['start']=='absent_in_stage',
             'contradictory exposure status')
        statuses[key] = status
    need(len(statuses)==50, 'incomplete exposure roster')
    return dict(schema=SCHEMA, evidence=pin, index=audit['index'], status=statuses,
                counts=dict(Counter(statuses.values())), outside_stage='unknown', visual_familiarity='unknown')


def prepare(training, adapter, geometry, train_starts):
    """Organizer supplies the physical digests in the same order as the combined examples."""
    need(type(train_starts) is list and len(train_starts)==len(training['samples']) and
         all(gate.pin(h) for h in train_starts) and not set(train_starts).intersection(geometry.values()),
         'incomplete training handovers or physical start reused')
    return enrollment(training,adapter,geometry)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inputs',type=Path,help='trusted organizer metadata, not a participant declaration')
    parser.add_argument('--pin',required=True,help='independent canonical SHA-256 of the input document')
    parser.add_argument('--out',required=True,type=Path,help='new v2 pairing evidence file')
    args = parser.parse_args()
    data = json.loads(args.inputs.read_bytes(),object_pairs_hook=gate.strict_object)
    gate.fields(data,('training','adapter','geometry','train_starts'))
    need(digest(data)==gate.pin(args.pin),'changed enrollment inputs')
    proof = prepare(**data)
    result = screen(proof,digest(proof),data['adapter'],data['geometry'])
    with args.out.open('xb') as out:
        out.write((json.dumps(proof,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode())
    print(json.dumps(result,sort_keys=True,indent=2))
