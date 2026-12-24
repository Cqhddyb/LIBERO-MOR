"""Check each 185-episode clean receipt independently of the incomplete diagnostic scores."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re

from audit_receipts import ARMS, HERE, check_training, clean_contrast, count, references, require

SIZES = {'libero_spatial': 10, 'libero_object': 7, 'libero_goal': 10, 'libero_10': 10}


def project(work):
    """Private step: require clean job completion and return counts, not task strings."""
    result = {}
    queue = (work / 'logs/queue01.log').read_text().splitlines()
    for gpu, arm in enumerate(ARMS):
        require(sum(line.rstrip().endswith(f' completed gpu={gpu} clean {arm}') for line in queue) == 1,
                'incomplete clean job')
        raw = (work / 'clean_retention' / f'{arm}.json').read_bytes()
        doc = json.loads(raw)
        require(doc['schema'] == 'claude-004-clean-retention-v1' and doc['arm'] == arm and
                doc['sealed_holdout_touched'] is False and doc['unsealed_tasks'] == 37 and
                doc['horizon'] == 10 and doc['seeds_per_task'] == 5, 'evaluation binding')
        require(doc['by_suite'].keys() == doc['by_task'].keys() == SIZES.keys(), 'suite set')
        data = {}
        for suite, n in SIZES.items():
            rows = sorted(doc['by_task'][suite].values(), key=lambda r: r['task_id'])
            require([r['task_id'] for r in rows] == list(range(n)), 'only exact permitted task IDs')
            require(all(r['total'] == 5 and r['sr'] == round(r['success']/5, 4) for r in rows), 'seeds')
            counts = [count(r['success'], 5) for r in rows]
            require(doc['by_suite'][suite] == dict(success=sum(counts), total=5*n, sr=round(sum(counts)/(5*n), 4)),
                    'per-suite totals')
            data[suite] = counts
        ok = sum(map(sum, data.values()))
        require(doc['overall'] == dict(success=ok, total=185, sr=round(ok/185, 4)), 'overall totals')
        result[arm] = dict(clean_per_task=data, clean_success=ok, clean_n=185,
                           final_sha256=doc['weights_sha256'], receipt_sha256=hashlib.sha256(raw).hexdigest())
    return result


def summarize(rows, training, replay=None):
    check_training(training)
    require(rows.keys() == training.keys(), 'incomplete arms')
    if replay is not None:
        require(replay['schema'] == 'stage8b-incomplete-v1' and replay['formal_complete'] is False and
                replay['arms'].keys() == rows.keys(), 'scoped diagnostic report only')
    old, _ = references()
    out = {}
    for arm, r in rows.items():
        t = training[arm]
        keys = ('clean_n', 'clean_success', 'clean_per_task', 'final_sha256')
        require(set(r) == {*keys, 'receipt_sha256'} and re.fullmatch('[0-9a-f]{64}', r['receipt_sha256']) and
                r['final_sha256'] == t['final_weights_sha256'], 'receipt binding')
        if replay is not None:
            d = replay['arms'][arm]
            require(d['formal_gate'] is None and all(r[k] == d[k] for k in keys), 'replay clean mismatch')
        out[arm] = clean_contrast(r, t['arm'], old)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--private-work', type=Path)
    p.add_argument('--replay', type=Path, help='Optional completed scoped report for a second comparison')
    p.add_argument('--receipt', type=Path, default=HERE / 'clean_only.json')
    args = p.parse_args()
    train = json.loads((HERE / 'training_2026-12-24.json').read_bytes())
    if args.private_work:
        data = project(args.private_work)
        print(json.dumps(dict(rows=data, summary=summarize(data, train)), indent=2, sort_keys=True))
        return
    obj = json.loads(args.receipt.read_bytes())
    rep = json.loads(args.replay.read_bytes()) if args.replay else None
    result = summarize(obj['rows'], train, rep)
    require(result == obj['summary'], 'clean summary drift')
    for k, d in result.items():
        delta = {s: v['delta_hits'] for s, v in d['by_source'].items()}
        print(k, d['prior'], '->', d['success'], '/ 185; shortfall', d['clean_shortfall'], '; delta', delta)
    print('Clean only. No diagnostic gate. Checked against scoped report:', rep is not None)


if __name__ == '__main__':
    main()
