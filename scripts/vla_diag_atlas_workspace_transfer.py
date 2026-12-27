"""Pair clean Atlas requests across workspaces, never treating a missing partner as a failure."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

import vla_diag_atlas_components as core
from vla_diag_atlas_breadth import need, valid_hash

# Orientation is physical, not determined by which submission supplied the row.
ROOMS = {'basket':('main','living'),'wooden_tray':('kitchen','study')}
METRICS = ('strict','tolerant','first_pass','ever_strict','lost_by_end','strict20','local')


def paired_flags(items):
    def table(k):
        counts = Counter((x[k],y[k]) for x,y in items if x[k] is not None and y[k] is not None)
        n = sum(counts.values())
        return dict(eligible=n,either_unknown=len(items)-n,both=counts[True,True],neither=counts[False,False],
                    first_only=counts[True,False],second_only=counts[False,True],
                    second_minus_first=(counts[False,True]-counts[True,False])/n if n else None)
    return dict(request_pairs=len(items),metrics={k:table(k) for k in METRICS})


def key(t):
    scene = t.scene
    receiver = scene.objects[3]
    # A distractor alters the context even when the requested predicate is unchanged.
    return (receiver,scene.objects,t.goal),ROOMS[receiver].index(scene.arena)


def measure(entries,profile):
    """Entries must have already passed the native physical gate for their actual workspace."""
    need(valid_hash(profile),'missing reference profile')
    groups = {}
    for t,layer,flags in entries:
        label,pos = key(t)
        need(layer is None or valid_hash(layer),'invalid response layer')
        need(all(type(flags[k]) is bool or (k in ('strict20','lost_by_end') and flags[k] is None)
                 for k in METRICS),'missing event')
        pair = groups.setdefault(label,{})
        need(pos not in pair,'expected at most one layout per graph and instruction')
        pair[pos] = (t,layer,flags)
    result = {}
    for receiver,direction in ROOMS.items():
        panel = {}
        for part in ('single','dual'):
            rows = {'same_layout':[],'changed_layout':[]}
            excluded = Counter()
            for (target,_,g),pair in groups.items():
                if target!=receiver or (g in core.GOALS)!=(part=='dual'):
                    continue
                if len(pair)!=2:
                    excluded['missing_first' if 0 not in pair else 'missing_second']+=1
                    continue
                (a,x,f),(b,y,h) = pair[0],pair[1]
                need(a.scene.detail(g)==b.scene.detail(g),'changed instruction or goal')
                if None in (x,y):
                    excluded['unknown_profile']+=1
                elif x!=profile or y!=profile:
                    excluded['off_profile']+=1
                else:
                    rows['same_layout' if a.init==b.init else 'changed_layout'].append((f,h))
            observed = sum(map(len,rows.values()))
            panel[part] = dict(observed_pair_slots=observed+sum(excluded.values()),eligible=observed,
                               excluded=dict(excluded),**{k:paired_flags(v) for k,v in rows.items()})
        result[receiver] = dict(order=list(direction),**panel)
    return result


def compare(first,second,profile):
    """Pass two (plan, trusted digest, data) triples, with one start per measured object graph."""
    need(valid_hash(profile),'unbound reference')
    a,b = first[0],second[0]
    checked = [core.score(*side) for side in (first,second)]
    need(core.bank.canonical(a['identity'])==core.bank.canonical(b['identity']) and a['horizon']==b['horizon'],
         'not the same policy, reset seed or cadence')
    scenes = [s['scene'] for plan in (a,b) for s in plan['starts']]
    need(len(scenes)==len(set(scenes)),'repeated workspace graph')
    summary = dict(schema='atlas-workspace-transfer-v1',profile=profile,plans=[c['plan_sha256'] for c in checked],
                   missing=[c['missing'] for c in checked],complete=all(c['complete'] for c in checked),scores=None)
    if not summary['complete']:
        return summary
    entries = []
    for plan,pin,data in (first,second):
        tasks = core.index(plan,pin)
        for row in data['rows']:
            result = row['result']
            t,budget,proof = tasks[result['key']]
            entries.append((t,proof['profile'],core.validate(t,budget,proof,result,plan)))
    summary['scores'] = measure(entries,profile)
    return summary


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('first','second'):
        parser.add_argument('--'+name,nargs=3,metavar=('PLAN','PIN','RESULTS'),required=True)
    parser.add_argument('--profile',required=True,help='trusted response fingerprint for the same policy')
    a = parser.parse_args()
    def side(plan,pin,data):
        return json.loads(Path(plan).read_bytes()),pin,json.loads(Path(data).read_bytes())
    card = compare(side(*a.first),side(*a.second),a.profile)
    print(json.dumps(card,sort_keys=True,allow_nan=False,indent=2))
    if not card['complete']:
        raise SystemExit(2)
