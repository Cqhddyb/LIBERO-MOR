"""Compare two policies' workspace changes on the intersection of verified opportunities.

Each policy supplies the same two start panels. An object group contains up to
four singles or two dual sentences. Signs are descriptive, not independent votes.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

import vla_diag_atlas_components as core
import vla_diag_atlas_workspace_transfer as workspace
from vla_diag_atlas_paired_components import sites
from vla_diag_atlas_breadth import need

VERSION = 'atlas-workspace-overlap-v1'
NAMES = ('left','right')
SIGNS = ('first_more','tie','second_more')


def joint(groups,unit):
    """One group = the same full object set in both rooms. Never fill missing goals with zeros."""
    sizes = Counter(map(len,groups.values()))
    need(unit in (2,4) and all(1<=size<=unit for size in sizes),'wrong group size')
    out = dict(object_groups=len(groups),complete_groups=sizes[unit],
               pairs_per_group={str(i):sizes[i] for i in range(1,unit+1)},
               request_pairs=sum(map(len,groups.values())))
    for j,name in enumerate(NAMES):
        out[name] = workspace.paired_flags([row[j] for entries in groups.values() for row in entries])
    def signs(complete):
        table = [[0]*3 for _ in SIGNS]
        for entries in groups.values():
            if complete and len(entries)!=unit:
                continue
            delta = [sum(int(b['strict'])-int(a['strict']) for a,b in (r[j] for r in entries)) for j in range(2)]
            i,j = [1+(v>0)-(v<0) for v in delta]
            table[i][j] += 1
        return table
    out['strict_group_direction'] = dict(order=list(SIGNS),all=signs(False),complete_only=signs(True))
    return out


def aggregate(rows):
    # Key: (receiver, all objects, assignment). A missing side never enters either policy's comparison.
    panels = {}
    for receiver,order in workspace.ROOMS.items():
        panel = dict(order=list(order))
        for label,unit in [('single',4),('dual',2)]:
            groups = defaultdict(list)
            excluded = Counter()
            total = 0
            for (kind,objects,goal),pair in rows.items():
                if kind!=receiver or (goal in core.GOALS)!=(unit==2):
                    continue
                total += 1
                if set(pair)!={0,1}:
                    excluded['missing_room'] += 1
                    continue
                a,b = pair[0],pair[1]
                need(a['instruction']==b['instruction'],'unmatched instruction')
                if a['init']!=b['init']:
                    excluded['changed_layout'] += 1
                elif not all(a['eligible']+b['eligible']):
                    excluded['unmatched_or_missing_response_profile'] += 1
                else:
                    groups[objects].append(tuple(zip(a['flags'],b['flags'],strict=True)))
            summary = joint(groups,unit)
            need(summary['request_pairs']+sum(excluded.values())==total,'lost opportunity')
            panel[label] = dict(summary,observed=total,excluded=dict(excluded))
        panels[receiver] = panel
    return panels


def compare(left,right,profiles):
    """Each side is two (plan, trusted digest, result) triples, in corresponding order."""
    need(len(left)==len(right)==len(profiles)==2,'expected two panels per policy')
    a,b = left[0][0]['identity'],right[0][0]['identity']
    need(a['policy']!=b['policy'] and a['reset_seed']==b['reset_seed'],'same policy or unmatched seeds')
    for x,y in zip(left,right,strict=True):
        need(sites(x[0])==sites(y[0]),'different reset, camera, or layout across policies')
    checks = [workspace.compare(*s,profile) for s,profile in zip((left,right),profiles,strict=True)]
    report = dict(schema=VERSION,profiles=list(profiles),plans=[c['plans'] for c in checks],
                  missing=[c['missing'] for c in checks],complete=all(c['complete'] for c in checks),scores=None)
    if not report['complete']:
        return report
    rows = defaultdict(dict)
    for x,y in zip(left,right,strict=True):
        by_policy = []
        for (plan,pin,results),profile in zip((x,y),profiles,strict=True):
            lookup = core.index(plan,pin)
            values = {}
            for item in results['rows']:
                row = item['result']
                trial,budget,proof = lookup[row['key']]
                flags = core.validate(trial,budget,proof,row,plan)
                values[trial.scene_id,trial.init,trial.goal] = (trial,proof['profile']==profile,flags)
            by_policy.append(values)
        need(by_policy[0].keys()==by_policy[1].keys(),'different assignments')
        for k,(t,matched,f) in by_policy[0].items():
            _,other,g = by_policy[1][k]
            group,pos = workspace.key(t)
            need(pos not in rows[group],'duplicate workspace request')
            rows[group][pos] = dict(init=t.init,instruction=t.scene.detail(t.goal),
                                    eligible=(matched,other),flags=(f,g))
    report['scores'] = aggregate(rows)
    return report


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    for side in NAMES:
        ap.add_argument('--'+side,nargs=3,action='append',metavar=('PLAN','PIN','RESULTS'),required=True)
    ap.add_argument('--profiles',nargs=2,required=True,metavar=('LEFT','RIGHT'))
    args = ap.parse_args()
    def load(s):
        return [(json.loads(Path(p).read_bytes()),h,json.loads(Path(r).read_bytes())) for p,h,r in s]
    printout = compare(load(args.left),load(args.right),args.profiles)
    print(json.dumps(printout,indent=2,sort_keys=True,allow_nan=False))
    if not printout['complete']:
        raise SystemExit(2)
