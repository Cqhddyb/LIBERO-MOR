"""Exact routing diagnostic at fixed skill counts within each returning controller.

Pass a verified crossover panel, not independently sampled successes. Each physical
return keeps all three of its outcomes. Only the allocation of actions varies.
"""
import argparse
from collections import Counter
from fractions import Fraction
import json
from math import comb
from pathlib import Path
import sys

if __package__:
    from . import vla_diag_rua_crossover as panel
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import vla_diag_rua_crossover as panel

ARMS = panel.ARMS
need = panel.need


def distribution(rows, counts):
    """Count labelled allocations by successes, with each allocation counted once."""
    n = len(rows)
    need(n and set(counts) == set(ARMS) and sum(counts.values()) == n and
         all(type(c) is int and c >= 0 for c in counts.values()), 'impossible action counts')
    h, a, b = (counts[x] for x in ARMS)
    # State after i returns: HOLD used, A used, successes. B used is implicit.
    dp = {(0, 0, 0): 1}
    for i, row in enumerate(rows):
        need(set(row) == set(ARMS) and all(type(x) is bool for x in row.values()), 'missing verdict')
        nxt = Counter()
        for (u, v, wins), ways in dp.items():
            if u < h:
                nxt[u+1, v, wins+row['hold']] += ways
            if v < a:
                nxt[u, v+1, wins+row['a']] += ways
            if i-u-v < b:
                nxt[u, v, wins+row['b']] += ways
        dp = nxt
    hist = Counter({w: mass for (u, v, w), mass in dp.items() if (u, v) == (h, a)})
    total = comb(n, h) * comb(n-h, a)
    marginal = sum(counts[arm] * sum(r[arm] for r in rows) for arm in ARMS)
    need(sum(hist.values()) == total and sum(w*m for w,m in hist.items()) * n == marginal * total,
         'assignment count or expectation mismatch')
    return hist


def convolve(x, y):
    out = Counter()
    for a, na in x.items():
        for b, nb in y.items():
            out[a+b] += na*nb
    return out


def rational(v):
    return dict(numerator=v.numerator, denominator=v.denominator)


def describe(hist, actual):
    need(actual in hist and hist[actual] > 0, 'observed assignment missing')
    total = sum(hist.values())
    mean = Fraction(sum(k*v for k,v in hist.items()), total)
    return dict(successes=actual, minimum=min(hist), maximum=max(hist), uniform=rational(mean),
                above_uniform=rational(actual-mean), shortfall=max(hist)-actual,
                assignments=total, histogram={str(w):hist[w] for w in sorted(hist)})


def evaluate(out, choices):
    """Use output from crossover.results; require both sources and a complete choice map."""
    need(type(choices) is dict and choices.keys() == out.keys() and
         all(c in panel.RELATIVE for c in choices.values()), 'unresolved choices')
    need({r['source'] for r in out.values()} == set(panel.POLICIES), 'need both returning controllers')
    for arm in ARMS:
        calls = [v[arm]['calls'] for v in out.values()]
        need(all(type(c) is int and (c == 0 if arm == 'hold' else c > 0) for c in calls) and
             len(set(calls)) == 1, 'unequal calls within arm')
    baseline = panel.score(out, choices)
    result = dict(schema='rua-source-fixed-routing-v1', returns=len(out), by_source={}, overall={})
    joint = {m:Counter({0:1}) for m in panel.METRICS}
    for source in panel.POLICIES:
        subset = {k:r for k,r in out.items() if r['source'] == source}
        words = {k:choices[k] for k in subset}
        scores = panel.score(subset, words)
        entry = dict(returns=len(subset), decisions={w:list(words.values()).count(w) for w in panel.RELATIVE})
        result['by_source'][source] = entry
        for metric in panel.METRICS:
            group = scores[metric]['policies']['selected']
            counts = group['allocation']
            rows = [{a:r[a][metric] for a in ARMS} for r in subset.values()]
            hist = distribution(rows, counts)
            summary = describe(hist, group['successes'])
            need(summary['uniform'] == group['same_allocation_uniform'], 'marginal mismatch')
            entry[metric] = dict(summary, allocation=counts, skill_calls=group['skill_calls'],
                                 gains=group['gains'], losses=group['losses'])
            joint[metric] = convolve(joint[metric], hist)
    for metric in panel.METRICS:
        selected = baseline[metric]['policies']['selected']
        summary = describe(joint[metric], selected['successes'])
        groups = [r[metric] for r in result['by_source'].values()]
        need(all(sum(r[k] for r in groups) == summary[k] for k in ('minimum','maximum','successes'))
             and sum(r['skill_calls'] for r in groups) == selected['skill_calls'], 'wrong conditioning')
        result['overall'][metric] = dict(summary, allocation=selected['allocation'],
            skill_calls=selected['skill_calls'], gains=selected['gains'], losses=selected['losses'],
            unconstrained_maximum=baseline[metric]['oracle'])
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('directory', type=Path)
    ap.add_argument('--pin', required=True)
    ap.add_argument('--choices', type=Path, required=True)
    args = ap.parse_args()
    plan = panel.read(args.directory / 'plan.json')
    rows = panel.read(args.directory / 'branches.json')
    choices = panel.read(args.choices)
    out = panel.results(plan, args.pin, rows)
    result = evaluate(out, choices)
    result.update(plan=args.pin, branches=panel.digest(rows), choices=panel.digest(choices))
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
