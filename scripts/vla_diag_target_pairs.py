"""Check a pinned supervised-target contrast within one checkpoint and stage.

The external auditor must authenticate the evidence, stage completeness and
mapping of request IDs to canonical targets. This tool never follows a URI.
It cannot support a claim about all pretraining or about visual familiarity.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

if __package__:
    from .vla_diag_supervision import Example, Stage, digest, need
else:
    from vla_diag_supervision import Example, Stage, digest, need

VERSION = 'vla-diag-supervised-target-pairs-v2'
IDENTITY = ('model','weights','stage')
MATCH = ('source','start','layout','template','geometry_sha256','seed','ticks','control_hz')


def fields(row,names):
    need(type(row) is dict and set(row)==set(names),'missing or unexpected fields')


def text(x):
    need(type(x) is str and x and x.strip()==x,'invalid identifier')
    return x


def pin(x):
    need(re.fullmatch('[0-9a-f]{64}',text(x)) and len(set(x))>1,'invalid digest')
    return x


def exposure(index,examples,*,weights):
    """Necessary target condition only; not the full pairing test."""
    a,b = examples
    need(a.target!=b.target and a.template==b.template,'need two targets and the same action template')
    return [index.lookup(x,weights=weights)['target']['status'] for x in (a,b)]


def audit(data,expected):
    need(digest(data)==pin(expected),'evidence differs from external commitment')
    fields(data,('schema','training','requests','pairs'))
    need(data['schema']==VERSION and all(type(data[k]) is list and data[k] for k in ('requests','pairs')),
         'empty or wrong protocol')
    tr = data['training']
    fields(tr,(*IDENTITY,'scope','expected','complete','samples'))
    need(tr['scope']=='sampled_action_targets' and type(tr['samples']) is list,'not supervised targets')
    identity = {k:text(tr[k]) for k in IDENTITY}
    rows = []
    for row in tr['samples']:
        fields(row,('example','count'))
        fields(row['example'],Example.__annotations__)
        rows.append((Example(**row['example']),row['count']))
    index = Stage(stage=tr['stage'],weights=tr['weights'],evidence=digest(tr),complete=tr['complete'],
                  samples=rows,expected=tr['expected'])
    supervised = {(x.template,x.target) for x,_ in rows}
    requests,unique = {},set()
    for r in data['requests']:
        fields(r,(*IDENTITY,*MATCH,'id','target','condition_hidden'))
        key = text(r['id'])
        need(key not in requests and all(r[k]==v for k,v in identity.items()),'duplicate or unbound request')
        need(r['condition_hidden'] is True and type(r['seed']) is int and r['seed']>=0 and
             all(type(r[k]) is int and r[k]>0 for k in ('control_hz','ticks')),'visible condition or missing budget')
        pin(r['geometry_sha256'])
        x = Example(**{k:r[k] for k in Example.__annotations__})
        signature = (x,r['seed'])
        need(signature not in unique,'same evaluation reused under another ID')
        unique.add(signature)
        requests[key] = r,x
    pairs,used = {},set()
    for p in data['pairs']:
        fields(p,('id','control','candidate','control_target','candidate_target'))
        key = text(p['id'])
        ids = tuple(text(p[k]) for k in ('control','candidate'))
        need(key not in pairs and len(set(ids))==2 and all(k in requests and k not in used for k in ids),
             'duplicate or unmapped pair')
        (ra,a),(rb,b) = [requests[k] for k in ids]
        need((a.target,b.target)==(p['control_target'],p['candidate_target']) and all(ra[k]==rb[k] for k in MATCH),
             'changed target, initial conditions, geometry, template or control budget')
        used.update(ids)
        observed = exposure(index,(a,b),weights=tr['weights'])
        start = index.lookup(a,weights=tr['weights'])['source_start']['status']
        if not index.complete:
            status = 'unknown'
        elif start!='absent_in_stage':
            status = 'training_start'
        elif (a.template,a.target) not in supervised:
            status = 'control_not_supervised_for_template'
        elif observed[1]!='absent_in_stage':
            status = 'candidate_was_supervised'
        else:
            status = 'held_out_as_stage_target'
        pairs[key] = dict(**{k:p[k] for k in p if k!='id'},target_status=observed,start=start,status=status)
    need(set(requests)==used,'unpaired request; do not drop rows')
    return dict(schema=VERSION,evidence=expected,identity=identity,index=index.pin,pairs=pairs,
                eligible=sum(r['status']=='held_out_as_stage_target' for r in pairs.values()),
                outside_stage='unknown',object_identity_unseen_claim_allowed=False,
                architecture_vs_exposure_conclusion_allowed=False,model_scores=0)


def strict_object(items):
    d = dict(items)
    need(len(d)==len(items),'duplicate JSON key')
    return d


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('evidence',type=Path)
    ap.add_argument('--pin',required=True,help='independently committed SHA-256 of canonical JSON without LF')
    args = ap.parse_args()
    doc = json.loads(args.evidence.read_bytes(),object_pairs_hook=strict_object)
    print(json.dumps(audit(doc,args.pin),indent=2,sort_keys=True,allow_nan=False))
