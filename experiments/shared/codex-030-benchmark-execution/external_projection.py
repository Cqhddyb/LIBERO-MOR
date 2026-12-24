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

SCHEMA = 'external-core-receipts-v1'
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


def header(meta):
    smoke = json.loads((HERE/'smoke/run.json').read_bytes())
    need(set(meta)==set(smoke) and meta['schema']==v.SCHEMA and meta['adapter']==smoke['adapter'] and
         meta['adapter']['file_sha256']==v.digest(HERE/'smolvla_external.py') and meta['nc']=={} and
         meta['official'] is False and meta['manifest_sha256']==v.MANIFEST_HASH and
         all(re.fullmatch('[0-9a-f]{64}',meta[k]) for k in ('ledger_sha256','replay_sha256')),'Adapter or manifest')
    spec = v.contract(meta['adapter']['interface'])
    eps,nc = v.selection(meta['split'],spec)
    need(not nc,'Unregistered exclusions')
    return spec,eps


def rebuild(doc):
    meta = doc['run']
    spec, eps = header(meta)
    need(doc['schema']==SCHEMA and doc['fields']==fields() and len(doc['rows'])==doc['exact_cpu']==len(eps),
         'Unsupported or incomplete projection')
    indices = [r[0] for r in doc['rows']]
    need(all(type(i) is int for i in indices) and sorted(indices)==list(range(len(eps))), 'Unmatched manifest')
    need(v.canonical_json_sha256(doc['rows']) == doc['ordered_rows_sha256'], 'Projected rows changed')
    rows = [restore(r[1:],eps[r[0]]) for r in doc['rows']]
    card = v.assemble_card(rows,meta,spec)
    stages = stage_report(rows,card)
    need(card['card_sha256']==doc['card_sha256'] and v.canonical_json_sha256(stages)==doc['stages_sha256'],
         'Projected card or events differ')
    return card,stages


def project(root):
    card,rows = verified(root)
    meta = card['provenance']
    _, eps = header(meta)
    order = {e['episode_id']:j for j,e in enumerate(eps)}
    data = [compress(r,order[r['episode_id']]) for r in rows]
    stages = stage_report(rows,card)
    doc = dict(schema=SCHEMA, run=meta, fields=fields(), exact_cpu=len(rows),
               ordered_rows_sha256=v.canonical_json_sha256(data), rows=data, card_sha256=card['card_sha256'],
               stages_sha256=v.canonical_json_sha256(stages))
    need(rebuild(doc)==(card,stages),'Lossy projection')
    return doc


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--private',type=Path,help='Generate projection from a fully verified private bundle')
    p.add_argument('--projection',type=Path,default=HERE/'external_core.json')
    p.add_argument('--report',choices=('card','stages'))
    args = p.parse_args()
    if args.private:
        data = project(args.private)
        need(data['run']['split']=='core','Only export a complete core run')
        with args.projection.open('x',encoding='utf8',newline='\n') as f:
            json.dump(data,f,separators=(',',':'),sort_keys=True,allow_nan=False)
            f.write('\n')
    card,stages = rebuild(json.loads(args.projection.read_bytes()))
    need(stages['split']=='core' and stages['n']==560, 'Only the complete Core self-check')
    if args.report:
        print(json.dumps(card if args.report=='card' else stages,sort_keys=True,indent=2,allow_nan=False))
    else:
        v.show(card)
        print('Rebuilt',card['card_sha256'],'from 560 projected rows; no physics rerun.')
