"""Locate takeover effects at equal direct-control cost using verified release forks.

Each final maneuver lasts 40 ticks. A takeover replaces 20 delegated ticks;
it does not extend the horizon. No extrapolation to missing actions or latency.
"""
import argparse
from fractions import Fraction
from itertools import accumulate
import json
from pathlib import Path

if __package__:
    from . import vla_diag_rua_rescue as rescue
else:
    import vla_diag_rua_rescue as rescue

METRICS = ('strict','tolerant','other_run3')
SIDES = ('normal','interrupted')
VERSION = 'rua-release-quota-v1'


def mean(n,d):
    q = Fraction(n,d)
    return dict(numerator=q.numerator,denominator=q.denominator)


def events(pairs,metric,takeovers):
    # Count an event, not utility: more other_run3 is not preferable.
    base = 0
    deltas = []
    original,swapped = [],[]
    for pair in pairs:
        left,right = [pair[side] for side in SIDES]
        a,b = left['selected'],right['selected']
        for row in (left,right):
            baseline = int(row['delegate'][metric])
            base += baseline
            deltas.append(int(row['direct'][metric])-baseline)
        original.append(left[a][metric]+right[b][metric])
        swapped.append(left[b][metric]+right[a][metric])
    # With exactly k replacements, add the k smallest/largest marginal changes.
    # A uniform k-subset includes each position with probability k / n.
    n = len(deltas)
    total = sum(deltas)
    lo = accumulate(sorted(deltas),initial=base)
    hi = accumulate(sorted(deltas,reverse=True),initial=base)
    curve = [dict(k=k,direct_ticks=20*k,minimum=x,maximum=y,uniform=mean(base*n+k*total,n))
             for k,(x,y) in enumerate(zip(lo,hi,strict=True))]
    by_pair = list(zip(original,swapped,strict=True))
    paired = dict(swap_all=sum(swapped),minimum=sum(map(min,by_pair)),maximum=sum(map(max,by_pair)),
                  uniform=mean(sum(original)+sum(swapped),2),
                  swap_adds_events=sum(x<y for x,y in by_pair),swap_removes_events=sum(x>y for x,y in by_pair))
    fixed = curve[takeovers]
    if not (fixed['minimum']<=paired['minimum']<=sum(original)<=paired['maximum']<=fixed['maximum']):
        raise ValueError('infeasible factual allocation')
    return dict(observed=sum(original),always_delegate=base,always_direct=base+total,
                fixed_total=fixed,fixed_by_pair=paired,curve=curve)


def summarize(pairs):
    counts = [sum(row[side]['selected']=='direct' for side in SIDES) for row in pairs]
    k = sum(counts)
    return dict(pairs=len(pairs),requests=2*len(pairs),final_ticks=80*len(pairs),
                direct_ticks=20*k,delegated_ticks=80*len(pairs)-20*k,takeovers=k,
                pairs_by_uses=[counts.count(i) for i in range(3)],
                events={m:events(pairs,m,k) for m in METRICS} if pairs else None)


def evaluate(doc):
    """Pass the exact 179 pair schema after verifying both branches and their cost."""
    if type(doc) is not dict:
        raise ValueError('expected registered release pairs')
    try:
        prior = rescue.evaluate(doc)
    except (TypeError,KeyError) as e:
        raise ValueError('incomplete registration or unknown branch fields') from e
    rows = doc['pairs']
    if any(row[s]['selected'] not in ('direct','delegate') for row in rows for s in SIDES):
        raise ValueError('cannot assign a cost to an invalid or unresolved request')
    result = dict(schema=VERSION,final_ticks_per_request=40,takeover_ticks=20,
                  new_physical_trials=0,scheduled=summarize(rows),
                  opportunities=summarize([row for row in rows if row['eligible']]))
    for name in ('scheduled','opportunities'):
        side = result[name]
        proof = prior[name]['all']
        if side['takeovers']!=proof['selected_direct']['n'] or side['requests']!=proof['total']:
            raise ValueError('inconsistent control totals')
        for m,row in (side['events'] or {}).items():
            for key,arm in [('observed','observed'),('always_delegate','delegate'),('always_direct','direct')]:
                if row[key]!=proof['results'][arm][m]['n']:
                    raise ValueError('event count drift')
    return result


def unique(items):
    d = dict(items)
    if len(d)!=len(items):
        raise ValueError('duplicate object key')
    return d


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('file',type=Path,help='JSON: preregistered keys, matched release pairs and both verified outcomes')
    params = ap.parse_args()
    print(json.dumps(evaluate(json.loads(params.file.read_bytes(),object_pairs_hook=unique)),
                     sort_keys=True,allow_nan=False,indent=2))
