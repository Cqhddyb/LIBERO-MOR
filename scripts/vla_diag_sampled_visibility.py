"""Require a sampled training image, not merely object presence in the scene.

This checks an independently committed observer ledger, not raw pixels. The
observer must authenticate object IDs, camera transforms, identity of the
training tensor at the policy input and completed optimizer updates. A positive
witness is not a claim that the model attended to the object or recognized it.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

if __package__:
    from . import vla_diag_target_pairs as target
else:
    import vla_diag_target_pairs as target

VERSION = 'vla-diag-sampled-view-v1'
need,digest = target.need,target.digest


def audit(data,expected):
    """Extend the stage-only target contrast with a positive visual witness.

    Stream entries are [sample-table index, frame]. Each ordinal refers to
    one used example, not one of the future actions in its training chunk.
    Unwitnessed frames are allowed but cannot establish absence.
    """
    need(target.pin(expected)==digest(data),'uncommitted visibility proof')
    target.fields(data,('schema','contrast','positions','views'))
    need(data['schema']==VERSION and type(data['views']) is list and type(data['positions']) is list,
         'wrong observer format')
    contrast = data['contrast']
    result = target.audit(contrast,digest(contrast))
    rows = contrast['training']['samples']
    seen = Counter()
    for pos in data['positions']:
        need(type(pos) is list and len(pos)==2 and all(type(k) is int and k>=0 for k in pos)
             and pos[0]<len(rows),'unknown sample or frame')
        seen[pos[0]] += 1
    need(seen==Counter({i:x['count'] for i,x in enumerate(rows)}),'sampler and image stream disagree')
    used = set()
    observed = defaultdict(set)
    for view in data['views']:
        target.fields(view,('ordinal','example','frame','camera','sensor','policy_input','active','area','pixels'))
        k,camera = view['ordinal'],target.text(view['camera'])
        need(type(k) is int and 0<=k<len(data['positions']) and (k,camera) not in used,
             'duplicate or unsampled witness')
        used.add((k,camera))
        i,frame = data['positions'][k]
        ex = rows[i]['example']
        need(view['example']==digest(ex) and type(view['frame']) is int and frame==view['frame'] and
             target.pin(view['sensor'])==target.pin(view['policy_input']),'wrong example, frame or input bytes')
        area,pixels = view['area'],view['pixels']
        need(type(area) is int and area>0 and type(pixels) is dict and type(view['active']) is bool and
             all(target.text(obj) and type(n) is int and n>=0 for obj,n in pixels.items()) and
             sum(pixels.values())<=area,'unknown or overlapping visible pixels')
        if view['active'] and pixels.get(ex['target'],0)>0:
            for obj,n in pixels.items():
                if obj!=ex['target'] and n>0:
                    observed[ex['source'],ex['layout'],ex['template'],ex['target'],obj].add(ex['start'])
    requests = {row['id']:row for row in contrast['requests']}
    checks = {}
    for key,p in result['pairs'].items():
        a = requests[p['control']]
        witnesses = observed[a['source'],a['layout'],a['template'],a['target'],p['candidate_target']]
        status = p['status']
        if status=='held_out_as_stage_target':
            status = 'visible_non_target' if witnesses else 'visibility_unverified'
        checks[key] = dict(status=status,training_starts_with_both=len(witnesses))
    return dict(schema=VERSION,identity=result['identity'],evidence=expected,index=result['index'],
                all_positions=len(data['positions']),witnessed_positions=len({i for i,_ in used}),
                stage_eligible=result['eligible'],visible_pairs=sum(v['status']=='visible_non_target'
                for v in checks.values()),pairs=checks,model_scores=0,outside_stage='unknown',
                recognition_claim_allowed=False)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('evidence',type=Path)
    ap.add_argument('--pin',required=True,help='external commitment of canonical JSON without LF')
    args = ap.parse_args()
    doc = json.loads(args.evidence.read_bytes(),object_pairs_hook=target.strict_object)
    print(json.dumps(audit(doc,args.pin),indent=2,sort_keys=True,allow_nan=False))
