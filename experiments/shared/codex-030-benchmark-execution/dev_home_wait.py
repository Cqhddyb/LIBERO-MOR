"""Secondary dev screen: verify both time windows, and the exact step-10 state."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re

from dev_home import HERE, LAYOUTS, check, pinned, require, summarize

V1 = '19bdd384584e0a07654491bc2c571dd449c016901b55ee14faacfe8bb950760c'
METRICS = ('initial_min_floor_contact_mm', 'wait_drift_mm', 'wait_xy_mm', 'post_drift_mm', 'post_xy_mm')


def timing_verdict(info):
    require(set(info) == {*METRICS, 'wait_status', 'post_status', 'handover_hash'}, 'timing fields')
    require(re.fullmatch('[0-9a-f]{64}', info['handover_hash']), 'step-10 state')
    for key in METRICS:
        v = info[key]
        if key == METRICS[0] and v is None:
            continue
        require(type(v) in (float, int) and math.isfinite(v), 'nonfinite timing')
    for prefix in ('wait', 'post'):
        peak = info[prefix + '_drift_mm']
        require(0 <= info[prefix + '_xy_mm'] <= peak + 1e-9, 'horizontal exceeds total')
        flags = set(info[prefix + '_status'].split('|'))
        require(flags == {'pass'} or flags <= {'drift', 'contact', 'goal'}, 'invalid status')
        require(('drift' in flags) == (peak > 10), '10 mm threshold')
    require(info['wait_status'] == 'drift', 'first window disagrees with archived v1')
    return 'drift' if info['wait_xy_mm'] > 10 else info['post_status']


def observe(env, row, state, boxes, swapped):
    from check_wait import observe as probe
    ref, _ = probe(env, row, state, boxes, swapped)
    info = {k: (float(ref[k]) if ref[k] != '' else None) for k in METRICS}
    info.update({k: ref[k] for k in ('handover_hash', 'wait_status', 'post_status')})
    return ref, dict(verdict=timing_verdict(info), timing=info)


def summarize_wait(groups):
    original = json.loads(pinned(HERE / 'dev_home.json', V1))
    check(original)
    require(all(all(r == {'verdict': 'drift'} for r in g['layouts'].values()) for g in original['groups']),
            'different v1 verdicts')
    values, clean = [], []
    for g in groups:
        require(set(g) == {'task', 'init', 'source', 'layouts'} and set(g['layouts']) == set(LAYOUTS), 'group')
        layouts = {}
        for k, r in g['layouts'].items():
            info = r['timing']
            require(timing_verdict(info) == r['verdict'], 'inconsistent screening decision')
            if r['verdict'] == 'pass':
                require(set(r) == {'verdict', 'starts', 'cells', 'timing'} and
                        r['starts'] == [info['handover_hash']] * 2, 'not the audited step-10 start')
            values.append(info)
            layouts[k] = {key: value for key, value in r.items() if key != 'timing'}
        clean.append(dict(g, layouts=layouts))
    result = summarize(clean)
    floor = [r[METRICS[0]] for r in values if r[METRICS[0]] is not None]
    result.update(schema='dev-home-wait-v2', v1_sha256=V1, windows=dict(
        layouts=len(values), floor_contact=len(floor), negative_floor_distance=sum(x < 0 for x in floor),
        min_floor_mm=min(floor, default=None), max_floor_mm=max(floor, default=None),
        post_pass=sum(r['post_status'] == 'pass' for r in values),
        peak_mm={k: max(r[k] for r in values) for k in METRICS[1:]}))
    return result


def check_wait(doc):
    rebuilt = summarize_wait(doc['groups'])
    require(doc['summary'] == rebuilt, 'wait summary mismatch')
    return rebuilt


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('report', type=Path, nargs='?', default=HERE / 'dev_home_wait.json')
    print(json.dumps(check_wait(json.loads(p.parse_args().report.read_bytes())), indent=2, sort_keys=True))
