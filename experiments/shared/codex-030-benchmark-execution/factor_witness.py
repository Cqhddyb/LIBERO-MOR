"""07e: independently check the full factor report against the compact event projection.

No imports from the evaluator or the production statistics engine. This is an
arithmetic check, not authentication of a rollout, policy, or training history.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
FITS = '2a1cc2646d5e444c4817e21c397abb7464f3964da19ca91cbff1065c654fb6cb'
CORE = 'dfc176704701903435cc9c47ed66ec99d04c0229c9110f900c468bea7d382c84'
SEEDS = (60701, 60702, 60703)
ARMS = ('A0D0', 'A0D1', 'A1D0', 'A1D1')
STEPS = (450, 1200)
LAYOUTS = ('original', 'swapped')
FIELDS = ('first strict other_run3 followed strict20 lost endpoint_contact grasp lift transport '
          'carried_clear regrasp partner_terminal').split()
N = 10_000


def check(ok, message):
    if not ok:
        raise ValueError('Factor witness: ' + message)


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def references():
    raw = (HERE/'factor_training.json').read_bytes()
    check(sha256(raw).hexdigest() == FITS, 'training receipt')
    train = json.loads(raw)
    refs = {(arm, 0, 0): (train['backbone'], None, None) for arm in ('A0', 'A1')}
    for run in train['runs']:
        for snapshot in run['snapshots']:
            key = run['arm'], run['seed'], snapshot['step']
            refs[key] = snapshot['weights'], run['initial_fit'], snapshot['fit']
    check(list(refs)[2:] == [(a,s,t) for s,a,t in product(SEEDS, ARMS, STEPS)], 'training order')
    manifest = json.loads((HERE.parent/'vla-diag-four-suite-core-probes/manifest_vla_diag_core_v1.json').read_bytes())
    check(manifest.pop('manifest_sha256') == CORE == sha256(canonical(manifest)).hexdigest(), 'Core manifest')
    suites = [e['suite'] for e in manifest['episodes'] if e['probe'] == 's0' and e['init_index'] == 4]
    check(sorted(Counter(suites).values()) == [5]*4, 'sentinels')
    return refs, suites


def controls(condition):
    # Only the two endpoint ranks are used for fitting checks. The lowest rank
    # is always replaced under D1; the highest rank is always retained.
    keys = set()
    for source in range(3):
        order = sorted(range(20, 40), key=lambda i: sha256(f'dev-layout-v1:{source}:{i}'.encode()).digest())
        for letter in 'AB':
            keys.add((source, order[0], 'swapped' if condition == 'D1' else 'original', letter))
            keys.add((source, order[-1], 'original', letter))
    return keys


def tally(records, keys):
    first, wins = Counter(), Counter()
    for key in keys:
        label = records[key][0]
        choice = label if label in ('other', 'none') else 'requested' if label == key[-1] else 'partner'
        first[choice] += 1
        wins[choice] += int(records[key][1])
    kinds = ('requested', 'partner', 'other', 'none')
    counts = {name: sum(records[k][i] is True for k in keys) for i, name in enumerate(FIELDS) if i}
    return dict(n=len(keys), first={k: first[k] for k in kinds}, strict_by_first={k: wins[k] for k in kinds}, **counts)


def recount(doc, report):
    refs, suites = references()
    check(doc['schema'] == 'dev-factor-projection-v1' and doc['fields'] == FIELDS and
          doc['training_sha256'] == FITS, 'projection identity')
    check(report['schema'] == 'dev-factor-statistics-v1' and report['attribution'] == 'not_identified'
          and report['official'] is False, 'interpretation')
    check(report['paired_bootstrap'] == dict(n=N, seed=60704, training_seeds=list(SEEDS), pairs=[0,1,2],
          suites=sorted(set(suites)), units='proportion difference'), 'bootstrap design')
    check(len(doc['rows']) == len(report['runs']) == 26, 'require 26 blocks')
    validation = set(product(range(3), range(40,50), LAYOUTS, 'AB'))
    seen, arrays, failures = set(), {}, []
    totals = Counter()
    for key, r, saved in zip(refs, doc['rows'], report['runs'], strict=True):
        arm, _, step = key
        weights, initial, loss = refs[key]
        check(canonical(r['key']) == canonical(key) and r['weights'] == weights and
              re.fullmatch('[0-9a-f]{64}', r['run']) and r['run'] not in seen, 'run binding')
        seen.add(r['run'])
        subsets = {d: controls(d) for d in (['D0', 'D1'] if not step else [arm[2:]])}
        fits = set.union(*subsets.values())
        check(len(fits) == (12 if step else 18) and len(r['dev']) == 120+len(fits), 'fit union')
        records = dict(zip(sorted(validation | fits), r['dev'], strict=True))
        for x in records.values():
            check(len(x) == len(FIELDS) and x[0] in ('A','B','other','none') and
                  all(type(y) is bool for j,y in enumerate(x) if j not in (0,4)) and
                  (type(x[4]) is bool if x[3] else x[4] is None), 'event columns')
        checks = {d: tally(records, keys) for d, keys in subsets.items()}
        if step:
            fit = checks[arm[2:]]
            passed = fit['first']['requested'] >= 9 and loss < initial
            fit.update(fit_ok=passed, loss=loss, loss_zero=initial, loss_delta=loss-initial)
            if not passed:
                failures.append(list(key))
        totals.update(validation=len(validation), fit=len(fits), clean_sentinel=len(r['clean']))
        check(len(r['clean']) == 20 and all(type(v) is bool for v in r['clean']), 'sentinel rows')
        clean = {s: [v for suite, v in zip(suites, r['clean'], strict=True) if s == suite] for s in sorted(set(suites))}
        cells = arrays[key] = {'clean_strict': np.array(list(clean.values()), dtype=float)}
        summaries = {}
        for layout in LAYOUTS:
            keys = [k for k in validation if k[2] == layout]
            summaries[layout] = dict(all=tally(records, keys),
                                     per_pair=[tally(records, [k for k in keys if k[0] == t]) for t in range(3)])
            # Each initial state contributes a single two-request mean, including failed grasps.
            pairs = np.empty((3, 10, 3))
            for t, i in product(range(3), range(40,50)):
                a, b = (records[t,i,layout,letter] for letter in 'AB')
                pairs[t,i-40] = [(a[0]=='A')+(b[0]=='B'), a[1]+b[1], a[2]+b[2]]
            for j, metric in enumerate(('requested','strict','other_run3')):
                cells[layout+'_'+metric] = pairs[:,:,j] / 2
        expected = dict(key=list(key), validation=summaries, controls=checks,
                        clean=dict(n=20, strict=sum(r['clean']), by_suite={s:sum(v) for s,v in clean.items()}))
        check(canonical(saved) == canonical(expected), f'block counts {key}')
    check(dict(totals) == report['n'] == dict(validation=3120, fit=324, clean_sentinel=520), 'denominators')
    check(report['fit_failures'] == failures, 'fit failures')
    return arrays, failures


def indices():
    """Materialize repeated cell positions instead of multiplying bootstrap count weights."""
    rng = np.random.default_rng(60704)
    seeds = rng.integers(3, size=(N,3))
    def sample(groups, width):
        starts = rng.integers(width, size=(N,groups,width))
        offsets = (seeds[:,:,None] * groups + np.arange(groups)) * width
        return (offsets[:,:,:,None] + starts[:,None]).reshape(N,-1)
    return sample(3,10), sample(4,5)


def estimate(cells, positions, baseline=False):
    # NumPy's default linear 2.5th and 97.5th percentiles, computed by order statistics.
    draws = cells.reshape(-1)[positions].mean(axis=1)
    cut = np.array([.025, .975]) * (N-1)
    i = cut.astype(int)
    draws.partition([*i, *(i+1)])
    interval = draws[i] + (cut-i)*(draws[i+1]-draws[i])
    omitted = [float(np.delete(cells, j, axis=1).mean()) for j in range(cells.shape[1])]
    point = dict(delta=float(cells.mean()), ci95=interval.tolist(), strata=cells.mean(axis=(0,2)).tolist(),
                 leave_one_out=omitted, leave_one_out_range=[min(omitted),max(omitted)])
    if not baseline:
        point['seed'] = [float(block.mean()) for block in cells]
    return point


def compare_point(actual, expected, name):
    check(actual.keys() == expected.keys(), name+' fields')
    for k,v in expected.items():
        arr = np.asarray(actual[k])
        check(arr.shape == np.shape(v) and arr.dtype.kind == 'f' and np.allclose(arr, v, rtol=0, atol=1e-12),
              name+' '+k)


def factorial(a,b,c,d):
    return dict(coverage_given_A0=b-a, coverage_given_A1=d-c, path_given_D0=c-a, path_given_D1=d-b,
                coverage_average=((b+d)-(a+c))/2, path_average=((c+d)-(a+b))/2,
                interaction=(d-b)-(c-a))


def decision(name, low, high, failures):
    involved = {'coverage_given_A0': ('A0D0','A0D1'), 'coverage_given_A1': ('A1D0','A1D1'),
                'path_given_D0': ('A0D0','A1D0'), 'path_given_D1': ('A0D1','A1D1')}.get(name, ARMS)
    fit = not any(arm in involved for arm, _, _ in failures)
    signs = set(np.sign([low['delta'], high['delta'], *high['seed'], *high['ci95']]))
    agrees = signs == {1} or signs == {-1}
    return dict(fit_ok=fit, same_nonzero_direction=agrees,
                response=('positive' if 1 in signs else 'negative') if fit and agrees else 'not_identified')


def verify(doc, report):
    cells, failures = recount(doc, report)
    dev, clean = indices()
    estimates = gates = 0
    check(report['effects'].keys() == cells['A0',0,0].keys(), 'metric grid')
    for metric, entries in report['effects'].items():
        check(set(entries) == {'zero_A1_minus_A0', 'contrasts', 'change_vs_own_zero'}, metric+' design')
        draws = clean if metric == 'clean_strict' else dev
        zeros = {a: np.stack([cells[a,0,0][metric]]*3) for a in ('A0','A1')}
        compare_point(entries['zero_A1_minus_A0'], estimate(zeros['A1']-zeros['A0'], draws, True), metric+' zero')
        estimates += 1
        contrasts, changes = [], []
        for t in STEPS:
            v = {a: np.stack([cells[a,s,t][metric] for s in SEEDS]) for a in ARMS}
            contrasts.append(factorial(v['A0D0'], v['A0D1'], v['A1D0'], v['A1D1']))
            changes.append({arm: v[arm]-zeros[arm[:2]] for arm in ARMS})
        for section, (early,late) in [('contrasts', contrasts), ('change_vs_own_zero', changes)]:
            check(entries[section].keys() == early.keys(), metric+' '+section)
            for k in early:
                saved = entries[section][k]
                primary = section == 'contrasts' and metric == 'swapped_requested'
                expected = {'450': estimate(early[k], draws), '1200': estimate(late[k], draws),
                            '1200_minus_450': estimate(late[k]-early[k], draws)}
                check(set(saved) == set(expected) | ({'gate'} if primary else set()), k+' dose grid')
                for dose, value in expected.items():
                    compare_point(saved[dose], value, f'{metric} {k} {dose}')
                    estimates += 1
                if primary:
                    # Apply strict sign comparisons to both arrays, even within floating-point tolerance.
                    for data in (saved, expected):
                        check(canonical(saved['gate']) == canonical(decision(k, data['450'], data['1200'], failures)),
                              k+' response gate')
                    gates += 1
    check((estimates, gates) == (238, 7), 'verification coverage')
    return dict(blocks=len(cells), denominators=report['n'], estimates_and_intervals=estimates,
                gates=gates, fit_failures=len(failures), arithmetic_only=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--projection', type=Path, default=HERE/'factor_projection.json')
    p.add_argument('--report', type=Path, help='Full JSON report, defaults to standard input')
    args = p.parse_args()
    doc = json.loads(args.projection.read_bytes())
    report = json.loads(args.report.read_bytes() if args.report else sys.stdin.buffer.read())
    print(json.dumps(verify(doc, report), sort_keys=True, allow_nan=False))
