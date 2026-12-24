"""Summarize all paired training logs. Never select a seed or a checkpoint by its loss."""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import re
from statistics import fmean

from dev_corpus import digest_file
from dev_home import require
from factor_data import write
from factor_model import BACKBONE
from factor_spec import ACCUM, ARMS, BUDGETS, MICRO, SEEDS, learning_rate, schedule_digest


def fixed_loss(x):
    require(len(x) == 12 and all(type(v) is float and 0 <= v < math.inf for v in x), 'Invalid controls')
    return fmean(x)


def validate(log, arm, seed, pin, step, root=None):
    require(arm in ARMS and seed in SEEDS and step in BUDGETS and log['schema'] == 'dev-factor-training-v1'
            and log['seed'] == seed and log['arm'] == arm and log['corpus'] == pin
            and log['backbone'] == BACKBONE['model.safetensors'] and log['validation_evaluated'] is False
            and log['parameter_counts'] == [450046176, 402737376], 'Training provenance')
    base_loss = fixed_loss(log['initial_fit'])
    require(len(log['history']) == step and [r['step'] for r in log['snapshots']] ==
            [n for n in BUDGETS if n <= step], 'Missing steps or snapshots')
    for j, (i, loss, norm, lr) in enumerate(log['history'], 1):
        require(type(i) is int and i == j and 0 <= loss < math.inf and 0 <= norm < math.inf and
                math.isclose(lr, learning_rate(i), rel_tol=1e-12), 'Bad update')
    snapshots = []
    for rec in log['snapshots']:
        n = rec['step']
        require(rec['schedule'] == schedule_digest(seed, n) and rec['exposures'] == n * ACCUM * MICRO,
                'Wrong sample stream')
        require(all(re.fullmatch('[0-9a-f]{64}', rec[k]) for k in ('weights','noise')), 'Missing binding')
        if root is not None:
            require(digest_file(root/f'weights-{n}.safetensors') == rec['weights'], 'Wrong checkpoint')
        snapshots.append(dict(step=n, fit=fixed_loss(rec['fit']), exposures=rec['exposures'],
                              weights=rec['weights'], schedule=rec['schedule'], noise=rec['noise'],
                              last50_loss=fmean(r[1] for r in log['history'][n-50:n])))
    return dict(arm=arm, seed=seed, initial_fit=base_loss, first50_loss=fmean(r[1] for r in log['history'][:50]),
                max_gradient=max(r[2] for r in log['history']), snapshots=snapshots)


def summary(root, pin):
    records = []
    weights, streams = set(), defaultdict(set)
    for seed in SEEDS:
        for arm in ARMS:
            path = root / f'{seed}-{arm}'
            source = path / 'complete.json'
            doc = json.loads(source.read_bytes())
            result = validate(doc, arm, seed, pin, BUDGETS[-1], path)
            for n, snap in enumerate(result['snapshots'], 1):
                step = snap['step']
                partial = json.loads((path / f'checkpoint-{step}.json').read_bytes())
                expected = {k:v for k,v in doc.items() if k not in ('elapsed_s', 'peak_allocated')}
                require(partial == dict(expected, history=doc['history'][:step], snapshots=doc['snapshots'][:n]),
                        'Training snapshot mismatch')
                streams[seed, step].add((snap['schedule'], snap['noise']))
                weights.add(snap['weights'])
            result.update(history_file_sha256=digest_file(source), seconds=doc['elapsed_s'])
            records.append(result)
    require(all(len(v) == 1 for v in streams.values()) and len(streams) == 6, 'Unpaired noise/time draws')
    require(len(weights) == 24, 'Repeated checkpoint')
    return dict(schema='dev-factor-fits-v1', runs=records, corpus=pin, rollout_evaluated=False,
                backbone=BACKBONE['model.safetensors'], matched_stochastic_streams=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--pin', required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    output = summary(a.root, a.pin)
    write(a.out, output)
    print('Verified', len(output['runs']), 'runs,', digest_file(a.out))
