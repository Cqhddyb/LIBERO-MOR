"""Do two earlier completion certificates still describe the same final window?

Use evaluator traces (not DONE messages) from the paired retention interface.
No policy, simulator, external dependency or inferred success on missing data.
"""
import argparse
from collections import Counter
from pathlib import Path
import sys

if __package__:
    from . import vla_diag_rua_retention as paired
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import vla_diag_rua_retention as paired

CUT, END, WINDOW = paired.CUT, paired.END, paired.WINDOW
LOCAL = '3' * WINDOW
METHODS = ('remember_return', 'latch_any_window', 'refresh_if_touched')
SCHEMA = 'rua-subgoal-cache-v1'


def trace(first, second):
    """One fixed-boundary execution, in execution order. Bit 0 goal, 1 direct contact, 2 finger."""
    paired.require(all(type(v) is str and len(v) == END and set(v) <= set('01234567')
                       for v in (first,second)), 'need two complete local event streams')
    at_return = first[:CUT].endswith(LOCAL)
    tail = first[CUT:]
    end_a, end_b = first.endswith(LOCAL), second.endswith(LOCAL)
    touched = any(ch in '4567' for ch in tail)
    first_bad = next((t for t,ch in enumerate(tail,1) if ch != '3'),None) if at_return else None
    missing = []
    if first_bad is not None:
        bits = int(tail[first_bad-1])
        if not bits & 1:
            missing.append('predicate')
        if not bits & 2:
            missing.append('direct_contact')
        if bits & 4:
            missing.append('release')
    return dict(at_return=at_return, first_end=end_a, second_end=end_b,
                synchronized=end_a and end_b, remember_return=at_return and end_b,
                latch_any_window=LOCAL in first[:CUT] and LOCAL in second[CUT:],
                refresh_if_touched=(end_a if touched else at_return) and end_b,
                touched=touched, first_bad_offset=first_bad, missing=missing)


def confusion(rows,method):
    counts = dict(tp=0,fp=0,fn=0,tn=0)
    for row in rows:
        positive,actual = row[method],row['synchronized']
        counts[('t' if positive==actual else 'f')+('p' if positive else 'n')] += 1
    n = counts['tp']+counts['fp']
    return dict(counts,accepted=n,false_share=counts['fp']/n if n else None)


def summarize(rows):
    rows = list(rows)
    paired.require(rows, 'empty panel')
    known = [r for r in rows if r['at_return']]
    invalid = [r for r in known if r['first_bad_offset'] is not None]
    lost = [r for r in invalid if not r['first_end']]
    labels = Counter('+'.join(r['missing']) for r in invalid)
    offsets = Counter(str(r['first_bad_offset']) for r in invalid)
    return dict(n=len(rows),synchronized=sum(r['synchronized'] for r in rows),
                opportunities=len(known),uninterrupted=len(known)-len(invalid),
                recovered=len(invalid)-len(lost),lost=len(lost),
                late_first=sum(not r['at_return'] and r['first_end'] for r in rows),
                invalidation_share=len(invalid)/len(known) if known else None,
                first_bad_offsets=dict(sorted(offsets.items(),key=lambda p:int(p[0]))),
                missing_conditions=dict(sorted(labels.items())),
                invalidated_without_finger=sum(not r['touched'] for r in invalid),
                lost_without_finger=sum(not r['touched'] for r in lost),
                rules={k:confusion(rows,k) for k in METHODS})


def score(plan,pin,rows):
    """Check every registered pair with the existing retention validator before counting."""
    base = paired.score(plan,pin,rows)
    by_arm = {r['arm']:r for r in rows}
    groups = {k:[] for k in paired.ORDERS}
    for case in plan['cases']:
        for order in paired.ORDERS:
            data = by_arm[case[order]]['events']
            ids = case['targets'] if order=='sentence' else case['targets'][::-1]
            groups[order].append(trace(*(data[k] for k in ids)))
    groups['all'] = groups['sentence'] + groups['reverse']
    return dict(schema=SCHEMA,plan=pin,submitted=base['submitted'],starts=base['starts'],
                requests=base['cases'],by_order={k:summarize(v) for k,v in groups.items()},
                strict_score=None,episode_clock=None)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path)
    parser.add_argument('--pin',required=True)
    args = parser.parse_args()
    result = score(paired.read(args.directory/'plan.json'),args.pin,paired.read(args.directory/'returns.json'))
    print(paired.encode(result).decode())
