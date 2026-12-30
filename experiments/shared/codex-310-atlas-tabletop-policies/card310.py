"""Full-panel tabletop coverage. Keep admitted directions, paired layouts and meanings separate."""
import argparse
from collections import Counter,defaultdict
from fractions import Fraction
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import receipt310 as reader
from receipt310 import BLOCKS, locked, read, pin, require
import card245 as previous
from summary245 import _group, _rate

METRICS = ('strict','tolerant')


def references():
    doc = previous.roster()
    require(pin(doc)==locked()['parent'] and pin(doc['profiles'])==pin(locked()['profiles']),
            'different policy, horizon or checkpoint')
    n,chain,data = previous.inventory.accepted(previous.HERE,previous.CHAIN)
    require(n==16 and chain==previous.CHAIN,'incomplete lower-surface reference')
    results = {m:{} for m in BLOCKS}
    for i,ref in enumerate(doc['rows']):
        if ref['layer']!='sorting':
            continue
        for m in BLOCKS:
            result = previous.check(doc,m,i,data[m][i])
            results[m][ref['request']] = {k:result[k] for k in METRICS}
    ids = {rid for v in locked()['groups'].values() for rid in v['low'].values()}
    require(len(ids)==106 and all(set(row)==ids for row in results.values()),'unmatched historical evidence')
    return results


def goal_table(groups,low,table,metric):
    """A goal contributes once, even when it has two lower controls and four tables."""
    require(metric in METRICS and groups,'invalid endpoint')
    for source,ledger in [('low',low),('table',table)]:
        keys = [key for g in groups.values() for key in g[source].values()]
        require(len(keys)==len(set(keys)) and set(keys)==set(ledger) and
                all(type(s[metric]) is bool for s in ledger.values()),'missing, repeated or unknown observation')
    all_tables,paired,per_goal = [],[],{}
    for goal,refs in groups.items():
        frames = {room:table[r][metric] for room,r in refs['table'].items()}
        earlier = {room:low[r][metric] for room,r in refs['low'].items()}
        require(2<=len(frames)<=4 and len(earlier)<=2 and frames.keys().isdisjoint(earlier),'wrong surface count')
        new = Fraction(sum(frames.values()),len(frames))
        old = Fraction(sum(earlier.values()),len(earlier)) if earlier else None
        all_tables.append(new)
        if old is not None:
            paired.append((old,new))
        per_goal[goal] = dict(low=earlier,table=frames,change=None if old is None else float(new-old))
    require(paired,'no common goal')
    def mean(xs):
        return float(sum(xs)/len(xs))
    before,after = map(list,zip(*paired))
    change = [y-x for x,y in paired]
    return dict(any_table=_rate(v>0 for v in all_tables),every_admitted=_rate(v==1 for v in all_tables),
                all_four=_rate(all(g['table'].values()) for g in per_goal.values() if len(g['table'])==4),
                equal_goal_sr=mean(all_tables),
                matched=dict(goals=len(paired),unmatched=len(groups)-len(paired),low=mean(before),table=mean(after),
                             delta=mean(change),higher=sum(v>0 for v in change),equal=change.count(0),
                             lower=sum(v<0 for v in change)),
                details=per_goal)


def summarize(table,low):
    """Project validated records; not a substitute for verifying their plan and evidence."""
    doc = locked()
    require(set(table)==set(low)==set(BLOCKS),'incomplete participants')
    out = {}
    for m,entries in table.items():
        require([r['request'] for r in entries]==[x['request'] for x in doc['rows']],'wrong panel or order')
        events,groups = {},defaultdict(list)
        for ref,row in zip(doc['rows'],entries,strict=True):
            events[ref['request']] = row['event']
            sample = dict(start=ref['start'],semantic=ref['semantic'],event=row['event'],clock=row['clock'])
            for key in ('all',ref['arena']):
                groups[key].append(sample)
        counts = {}
        for key,rows in groups.items():
            counts[key] = _group(rows)
            counts[key]['both_directions'] = {k:_rate(a['event'][k] and b['event'][k] for a,b in
                                                       zip(rows[::2],rows[1::2],strict=True)) for k in METRICS}
        goals = {k:goal_table(doc['groups'],low[m],events,k) for k in METRICS}
        require(counts['all']['goals']['at_least_once']==goals['strict']['any_table'] and
                counts['all']['goals']['every_tested']==goals['strict']['every_admitted'] and
                counts['all']['starts']['both']==counts['all']['both_directions']['strict']['yes'],
                'inconsistent layout or goal denominators')
        out[m] = dict(groups=counts,coverage=goals)
    contrasts = {}
    for k in METRICS:
        totals = Counter((a['event'][k],b['event'][k]) for a,b in zip(table['molmo'],table['tbd'],strict=True))
        contrasts[k] = dict(both=totals[True,True],neither=totals[False,False],
                            molmo_only=totals[True,False],tbd_only=totals[False,True])
    return dict(policies=out,paired_requests=contrasts)


def complete(panel,expected):
    require(set(panel)==set(locked()['parts']) and pin(panel)==expected,'incomplete or untrusted joint ledger')
    records = {m:[] for m in BLOCKS}
    checks = {}
    for part,(start,stop) in sorted(locked()['parts'].items(),key=lambda x:x[1][0]):
        rows = panel[part]
        checks[part] = reader.paired(part,rows)
        for m in BLOCKS:
            for i,r in zip(range(start,stop),rows[m],strict=True):
                records[m].append(dict(request=r['ticket']['request'],event=reader.check(m,i,r),
                                       clock=r['online']['clock']['full']))
    return dict(plan=reader.PLAN,ledger=expected,reference=previous.CHAIN,parts=checks,
                **summarize(records,references()))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('panel',nargs='?',type=Path)
    parser.add_argument('--pin')
    args = parser.parse_args()
    if not args.panel:
        require(args.pin is None,'no panel for supplied pin')
        old = references()
        doc = dict(reference=previous.CHAIN,observations=pin(old),low_requests=len(old['molmo']),
                   table_requests_read=0,policy_calls=0,comparison=None)
    else:
        doc = complete(read(args.panel),args.pin)
    print(json.dumps(doc,sort_keys=True,allow_nan=False))
