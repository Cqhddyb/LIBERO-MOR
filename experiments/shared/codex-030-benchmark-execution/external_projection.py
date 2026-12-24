"""Project a completed external self-check into small, auditable card and stage statistics.

This does not reconstruct a CPU replay, authenticate a policy or replace a four-file bundle.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag as v
from vla_diag_compare import verified
from vla_diag_stages import need, stage_report

SCHEMA = 'external-core-receipts-v2'
SCORE = ('strict','relaxed','other_run3','touch_first','grasp_first','goal_first','strict_first',
         'goal_maintained','terminal_contact_steps','strict20')
FIRST = ('first_grasp_label','first_grasp_instance','first_grasp_step')
EXTRA = {'C3b_grasp_slip':('c3b_trigger_step','c3b_confirmed_drop','c3b_regrasp_after_drop',
                           'c3b_relift_after_drop'),
         'C5b_subgoal_interrupt':('c5b_trigger_step','c5b_sg1_undo','c5b_recontact_loopback')}


def fields():
    return dict(index='position in applicable manifest order',score=list(SCORE),first=list(FIRST),
                extra={k:list(v) for k,v in EXTRA.items()}, C2_rebind=['shortcut_strict'])


def compress(row, position):
    score,events = row['score'],row['probe_events']
    probe = row['probe']
    return [position,*[score[k] for k in SCORE],*[events[k] for k in FIRST+EXTRA.get(probe,())],
            *([score['shortcut_strict']] if probe=='C2_rebind' else [])]


def restore(values,ep):
    probe = ep['probe']
    labels = FIRST+EXTRA.get(probe,())
    n = len(SCORE)
    need(len(values)==n+len(labels)+int(probe=='C2_rebind'), 'Wrong compact row shape')
    sc = dict(zip(SCORE,values[:n],strict=True))
    pe = dict(zip(labels,values[n:n+len(labels)],strict=True))
    need(all(type(sc[k]) is bool for k in ('strict','relaxed','other_run3','goal_maintained')), 'Score flags')
    need(all(re.fullmatch('[A-Za-z0-9_-]{1,100}',x) for x in list(sc['terminal_contact_steps'])+
             ([pe['first_grasp_instance']] if pe['first_grasp_instance'] is not None else [])), 'Instance format')
    if probe=='C2_rebind':
        need(type(values[-1]) is bool,'Missing shortcut outcome')
        sc['shortcut_strict'] = values[-1]
    if probe=='C3b_grasp_slip':
        pe['c3b_triggered'] = pe['c3b_trigger_step'] is not None
    if probe=='C5b_subgoal_interrupt':
        pe['c5b_sg1_reached'] = pe['c5b_trigger_step'] is not None
        pe['c5b_loopback_or_undo'] = pe['c5b_sg1_undo'] or pe['c5b_recontact_loopback']
    t = sc['strict_first']
    sc.update(horizon=ep['max_steps'],followed=t is not None and t+20<=ep['max_steps'],
              endpoint_strict_loss=(not sc['strict']) if t is not None else None)
    return dict(ep,score=sc,probe_events=pe)


def header(meta, expected=None):
    smoke = json.loads((HERE/'smoke/run.json').read_bytes())
    if expected is None:
        expected = smoke['adapter']
        need(expected['file_sha256']==v.digest(HERE/'smolvla_external.py'),'Changed external worker')
    need(set(meta)==set(smoke) and meta['schema']==v.SCHEMA and meta['adapter']==expected and meta['nc']=={} and
         meta['official'] is False and meta['manifest_sha256']==v.MANIFEST_HASH and
         all(re.fullmatch('[0-9a-f]{64}',meta[k]) for k in ('ledger_sha256','replay_sha256')),'Adapter or manifest')
    spec = v.contract(meta['adapter']['interface'])
    eps,nc = v.selection(meta['split'],spec)
    need(not nc,'Unregistered exclusions')
    return spec,eps


def unpack(doc, expected=None):
    meta = doc['run']
    spec, eps = header(meta,expected)
    need(doc['schema']==SCHEMA and doc['fields']==fields() and len(doc['rows'])==doc['exact_cpu']==len(eps),
         'Unsupported or incomplete projection')
    indices = [r[0] for r in doc['rows']]
    need(all(type(i) is int for i in indices) and sorted(indices)==list(range(len(eps))), 'Unmatched manifest')
    need(v.canonical_json_sha256(doc['rows']) == doc['ordered_rows_sha256'], 'Projected rows changed')
    rows = [restore(r[1:],eps[r[0]]) for r in doc['rows']]
    # Each position is a manifest ID, not a mutable line number in the private run.
    starts = doc['handover_by_index']
    need(len(starts)==len(eps) and all(re.fullmatch('[a-f0-9]{64}',x) for x in starts) and
         re.fullmatch('[a-f0-9]{64}',doc['non_timing_ledger_sha256']), 'Missing handover or trajectory commitment')
    need(v.canonical_json_sha256([starts,doc['non_timing_ledger_sha256'],meta])==doc['bindings_sha256'],
         'Changed run bindings')
    layouts = {}
    for row,packed in zip(rows,doc['rows'],strict=True):
        row['handover_state_sha256'] = h = starts[packed[0]]
        if row['probe'] in ('s0','C2_rebind','C1_spatial','C1C2_swapped_B'):
            key = row['pair_group_id'],row['probe'] in ('C1_spatial','C1C2_swapped_B')
            need(layouts.setdefault(key,h)==h, 'Unmatched rebind start')
    card = v.assemble_card(rows,meta,spec)
    stages = stage_report(rows,card)
    need(card['card_sha256']==doc['card_sha256'] and v.canonical_json_sha256(stages)==doc['stages_sha256'],
         'Projected card or events differ')
    return card,stages,rows


def rebuild(doc):
    return unpack(doc)[:2]


def pack(card,rows,expected=None):
    meta = card['provenance']
    _, eps = header(meta,expected)
    order = {e['episode_id']:j for j,e in enumerate(eps)}
    data = [compress(r,order[r['episode_id']]) for r in rows]
    stages = stage_report(rows,card)
    ordered = sorted(rows,key=lambda r:order[r['episode_id']])
    starts = [r['handover_state_sha256'] for r in ordered]
    # A private-file commitment: unlike event counts this cannot be rederived from the projection.
    baseline = v.canonical_json_sha256([{k:value for k,value in r.items()
                                        if k not in ('motion','replan_latencies_ms')} for r in ordered])
    doc = dict(schema=SCHEMA, run=meta, fields=fields(), exact_cpu=len(rows),
               handover_by_index=starts, non_timing_ledger_sha256=baseline,
               bindings_sha256=v.canonical_json_sha256([starts,baseline,meta]),
               ordered_rows_sha256=v.canonical_json_sha256(data), rows=data, card_sha256=card['card_sha256'],
               stages_sha256=v.canonical_json_sha256(stages))
    need(unpack(doc,expected)[:2]==(card,stages),'Lossy projection')
    return doc


def project(root):
    return pack(*verified(root))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--private',type=Path,help='Generate projection from a fully verified private bundle')
    p.add_argument('--projection',type=Path,default=HERE/'external_core.json')
    p.add_argument('--report',choices=('card','stages','markdown','sensors','sensors-markdown',
                                       'binding','binding-markdown'))
    args = p.parse_args()
    if args.private:
        data = project(args.private)
        need(data['run']['split']=='core','Only export a complete core run')
        with args.projection.open('x',encoding='utf8',newline='\n') as f:
            json.dump(data,f,separators=(',',':'),sort_keys=True,allow_nan=False)
            f.write('\n')
    card,stages,rows = unpack(json.loads(args.projection.read_bytes()))
    need(stages['split']=='core' and stages['n']==560, 'Only the complete Core self-check')
    if args.report in ('sensors','sensors-markdown','binding','binding-markdown'):
        if args.report.startswith('binding'):
            from vla_diag_binding import render, binding_report as build
        else:
            from vla_diag_sensors import render, sensor_report as build
        data = build(card,rows)
        if args.report.endswith('-markdown'):
            print(render(data),end='')
        else:
            print(json.dumps(data,sort_keys=True,indent=2,allow_nan=False))
    elif args.report=='markdown':
        from vla_diag_motion import motion_report
        from vla_diag_report import render
        print(render(card,stages,motion_report(rows,card)),end='')
    elif args.report:
        print(json.dumps(card if args.report=='card' else stages,sort_keys=True,indent=2,allow_nan=False))
    else:
        v.show(card)
        print('Rebuilt',card['card_sha256'],'from 560 projected rows; no physics rerun.')
