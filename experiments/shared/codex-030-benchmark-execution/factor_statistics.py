"""07d: matched conditional contrasts from complete public projections, never from selected wins."""
from __future__ import annotations

import argparse
from collections import Counter
from functools import lru_cache
import json
import math
from pathlib import Path
import re

import numpy as np

from dev_home import HERE, LAYOUTS, require
from factor_integrity import digest_file
from factor_eval_spec import BASELINES, clean_sentinel, controls, dev_keys, run_keys
from factor_rollout_audit import DEV_FIELDS, bindings, read
from factor_spec import ARMS, BUDGETS, SEEDS, schedule_digest

# A0D0, A0D1, A1D0, A1D1. Using the same resampled cells is essential for all differences.
CONTRASTS = {
    'coverage_given_A0': (-1, 1, 0, 0), 'coverage_given_A1': (0, 0, -1, 1),
    'path_given_D0': (-1, 0, 1, 0), 'path_given_D1': (0, -1, 0, 1),
    'coverage_average': (-.5, .5, -.5, .5), 'path_average': (-.5, -.5, .5, .5),
    'interaction': (1, -1, -1, 1),
}
FIT_PIN = '2a1cc2646d5e444c4817e21c397abb7464f3964da19ca91cbff1065c654fb6cb'
N_BOOT = 10000
BOOT_SEED = 60704
CHOICES = ('requested','partner','other','none')
MEASURES = ('requested','strict','other_run3')


def is_digest(x):
    return isinstance(x, str) and re.fullmatch('[0-9a-f]{64}',x) is not None


def training_check(training):
    weights = bindings(training)
    fits, streams = {}, {}
    expected = [(s,a) for s in SEEDS for a in ARMS]
    require([(r['seed'], r['arm']) for r in training['runs']] == expected, 'Expected ordered twelve runs')
    schedules = {(s,t):schedule_digest(s,t) for s in SEEDS for t in BUDGETS}
    def loss(x):
        return type(x) is float and 0 <= x < math.inf
    for run in training['runs']:
        s,a = run['seed'],run['arm']
        require(is_digest(run['history_file_sha256']) and loss(run['initial_fit']) and
                [v['step'] for v in run['snapshots']] == list(BUDGETS), 'Missing history or checkpoint')
        for v in run['snapshots']:
            t = v['step']
            require(loss(v['fit']) and is_digest(v['noise']) and v['exposures'] == t*16 and
                    v['schedule'] == schedules[s,t] and streams.setdefault((s,t),v['noise']) == v['noise'],
                    'Unmatched noise, budget or sample stream')
            fits[a,s,t] = (run['initial_fit'],v['fit'])
    require(len(set(streams.values())) == 6, 'Repeated stochastic stream')
    return weights, fits


def fit_receipts(path):
    from statistics import median
    require(digest_file(path)==FIT_PIN, 'Unrecognized public fit receipts')
    weights, fits = training_check(read(path))
    by_dose = {}
    for t in BUDGETS:
        pairs = [v for key,v in fits.items() if key[2]==t]
        by_dose[str(t)] = dict(runs=len(pairs), lower_fixed_loss=sum(b<a for a,b in pairs),
                               median_zero=median(a for a,b in pairs), median_fit=median(b for a,b in pairs))
    return dict(training_sha256=FIT_PIN, distinct_snapshots=len(set(weights.values()))-1,
                fixed_control_loss=by_dose, closed_loop_assessed=False)


def decode(key, record):
    require(len(record) == len(DEV_FIELDS) and record[0] in ('A','B','other','none') and
            all(type(x) is bool for j,x in enumerate(record) if j not in (0,4)) and
            (type(record[4]) is bool if record[3] else record[4] is None), 'Invalid projection flags')
    r = dict(zip(DEV_FIELDS,record,strict=True))
    first = r.pop('first')
    choice = first if first in ('other','none') else ('requested' if first==key[3] else 'partner')
    require(not (r['strict'] and (r['lost'] or r['endpoint_contact'])) and
            (not r['followed'] or r['lost'] or r['strict']) and
            (choice != 'requested' or r['grasp']) and (choice!='none' or not r['grasp']) and
            r['carried_clear'] <= r['transport'] <= r['lift'] <= r['grasp'] and r['regrasp'] <= r['grasp'],
            'Inconsistent projected events')
    return dict(r,choice=choice,requested=choice=='requested')


def count(rows):
    first = Counter(r['choice'] for r in rows)
    joint = Counter(r['choice'] for r in rows if r['strict'])
    flags = {k:sum(r[k] is True for r in rows) for k in DEV_FIELDS[1:]}
    return dict(n=len(rows), first={c:first[c] for c in CHOICES}, strict_by_first={c:joint[c] for c in CHOICES},
                **flags)


@lru_cache(maxsize=1)
def sentinel_groups():
    eps = clean_sentinel()
    return {suite:[j for j,e in enumerate(eps) if e['suite']==suite] for suite in sorted({e['suite'] for e in eps})}


def parse(row, key, fits):
    arm,seed,step = key
    records = {k:decode(k,x) for k,x in zip(dev_keys(arm),row['dev'],strict=True)}
    clean = row['clean']
    require(len(clean)==20 and all(type(v) is bool for v in clean), 'Incomplete sentinel')
    clean_cells = np.array([[clean[j] for j in indices] for indices in sentinel_groups().values()],dtype=float)
    levels, stats = {'clean_strict':clean_cells}, {}
    for layout in LAYOUTS:
        # Pair A and B before resampling. Unsuccessful requests and no-grasps remain in both means.
        rows = [records[t,i,layout,letter] for t in range(3) for i in range(40,50) for letter in 'AB']
        stats[layout] = dict(all=count(rows), per_pair=[count(rows[j:j+20]) for j in range(0,60,20)])
        for metric in MEASURES:
            levels[f'{layout}_{metric}'] = np.array([r[metric] for r in rows],float).reshape(3,10,2).mean(-1)
    checks = {d:count([records[k] for k in controls(d)]) for d in (('D0','D1') if not step else [arm[2:]])}
    if step:
        before,after = fits[key]
        check = checks[arm[2:]]
        check.update(loss_zero=before,loss=after,loss_delta=after-before,
                     fit_ok=check['first']['requested']>=9 and after<before)
    return levels, dict(key=list(key), validation=stats, controls=checks,
                        clean=dict(n=20,strict=sum(clean), by_suite=dict(zip(sentinel_groups(),
                                     clean_cells.sum(axis=1).astype(int).tolist(),strict=True))))


def validate(doc, training, binding):
    require(doc['schema']=='dev-factor-projection-v1' and doc['fields']==list(DEV_FIELDS) and
            doc['training_sha256']==binding and is_digest(binding), 'Wrong training or projection')
    weights,fits = training_check(training)
    arrays, summaries, good, receipts = {}, [], {}, set()
    for key,r in zip(run_keys(),doc['rows'],strict=True):
        require(tuple(r['key']) == key and r['weights']==weights[key] and is_digest(r['run']) and
                r['run'] not in receipts, 'Missing, duplicate or mismatched rollout')
        receipts.add(r['run'])
        arrays[key],summary = parse(r,key,fits)
        summaries.append(summary)
        if key[2]:
            good[key] = summary['controls'][key[0][2:]]['fit_ok']
    return arrays, summaries, good


def resampling(n=N_BOOT):
    """One crossed seed draw and one within-stratum source draw, shared across the entire table."""
    rng = np.random.default_rng(BOOT_SEED)
    def counts(groups,size):
        draws = rng.integers(size,size=(n,groups,size))
        result = np.zeros((n,groups,size),dtype=np.int16)
        np.add.at(result,(np.arange(n)[:,None,None],np.arange(groups)[None,:,None],draws),1)
        return result
    seed = counts(1,len(SEEDS))[:,0]
    def paired(groups,size):
        weights = seed[:,:,None,None]*counts(groups,size)[:,None,:,:]
        return weights.reshape(n,-1).astype(float)
    return paired(3,10), paired(4,5)


def point(cells, weights):
    # [seeds, fixed object pairs (or suites), initial states (or suite sources)]
    require(cells.shape in ((3,3,10),(3,4,5)) and weights.shape[1]==cells.size,'Mismatched bootstrap')
    samples = (weights @ cells.ravel())/cells.size
    strata = cells.mean(axis=(0,2))
    loo = (strata.sum()-strata)/(len(strata)-1)
    return dict(delta=float(cells.mean()), ci95=np.percentile(samples,[2.5,97.5]).tolist(),
                seed=cells.mean(axis=(1,2)).tolist(), strata=strata.tolist(),
                leave_one_out=loo.tolist(), leave_one_out_range=[float(loo.min()),float(loo.max())])


def gate(low, high, fits):
    values = [low['delta'],high['delta'],*high['seed'],*high['ci95']]
    direction = 1 if all(v>0 for v in values) else -1 if all(v<0 for v in values) else 0
    return dict(fit_ok=all(fits),same_nonzero_direction=bool(direction),
                response=('positive' if direction>0 else 'negative') if direction and all(fits) else 'not_identified')


def effects(arrays, good, n=N_BOOT):
    dev, clean = resampling(n)
    out = {}
    for measure in arrays['A0',0,0]:
        weights = clean if measure=='clean_strict' else dev
        initial = [arrays[a,0,0][measure] for a in BASELINES]
        zero = point(np.repeat((initial[1]-initial[0])[None,:,:],3,axis=0),weights)
        zero.pop('seed')  # one shared, untrained contrast, not three new observations
        item = out[measure] = dict(zero_A1_minus_A0=zero, contrasts={}, change_vs_own_zero={})
        cells = np.array([[[arrays[a,s,t][measure] for s in SEEDS] for a in ARMS] for t in BUDGETS])
        def doses(values):
            return {'450':point(values[0],weights),'1200':point(values[1],weights),
                    '1200_minus_450':point(values[1]-values[0],weights)}
        for j,arm in enumerate(ARMS):
            item['change_vs_own_zero'][arm] = doses(cells[:,j] - initial[BASELINES.index(arm[:2])])
        for name,coef in CONTRASTS.items():
            result = doses(np.einsum('a,tasij->tsij',coef,cells))
            if measure=='swapped_requested':
                checks = [good[a,s,t] for a,c in zip(ARMS,coef,strict=True) if c for s in SEEDS for t in BUDGETS]
                result['gate'] = gate(result['450'],result['1200'],checks)
            item['contrasts'][name] = result
    return out


def report(doc,training,binding):
    arrays,summaries,good = validate(doc,training,binding)
    return dict(schema='dev-factor-statistics-v1', official=False, attribution='not_identified',
                n=dict(validation=3120,fit=324,clean_sentinel=520), runs=summaries,
                paired_bootstrap=dict(n=N_BOOT,seed=BOOT_SEED,training_seeds=list(SEEDS),
                    pairs=[0,1,2],suites=list(sentinel_groups()),units='proportion difference'),
                fit_failures=[list(k) for k,v in good.items() if not v],effects=effects(arrays,good))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--training',type=Path,default=HERE/'factor_training.json')
    p.add_argument('--projection',type=Path,default=HERE/'factor_projection.json')
    p.add_argument('--full',action='store_true',help='Include every per-run count and paired interval')
    p.add_argument('--training-only',action='store_true',help='Check published offline fit receipts only')
    args = p.parse_args()
    if args.training_only:
        print(json.dumps(fit_receipts(args.training),sort_keys=True,indent=2,allow_nan=False))
        raise SystemExit(0)
    result = report(read(args.projection),read(args.training),digest_file(args.training))
    if not args.full:
        values = result.pop('effects')
        result.pop('runs')
        result['primary'] = {k:{'gate':v['gate'], 'swapped_first':v['1200'],
            'other_1200_deltas':{m:f['contrasts'][k]['1200']['delta'] for m,f in values.items() if m!='swapped_requested'}}
            for k,v in values['swapped_requested']['contrasts'].items()}
        result['zero_A1_minus_A0'] = {k:v['zero_A1_minus_A0']['delta'] for k,v in values.items()}
    print(json.dumps(result,allow_nan=False,sort_keys=True,indent=2))
