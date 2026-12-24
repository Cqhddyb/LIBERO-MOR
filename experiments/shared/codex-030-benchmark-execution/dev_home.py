"""Dev-home-v1: select only three known assets and audit the complete pairing grid.

Default offline check needs the repository and Python, not the simulator or weights.
No score in this module is a policy evaluation or a training authorization.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import sys

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
LIB = SHARED.parents[1] / 'libero/libero'
sys.path.insert(0, str(SHARED / 'gemini-001'))
from audit_confounds import load_pruned_init_stdlib, parse_bddl_sections, parse_regions

DEV = ('alphabet_soup', 'bbq_sauce', 'butter')
PAIRS = (2, 0, 1)
SPLITS = {'train_pool': range(20, 40), 'validation_pool': range(40, 50)}
LAYOUTS = ('original', 'swapped')
PINS = (
    ('df088984da13131f8332ee0f13a7896c6a97afd02ee5007a42e8fc5e0893571e',
     'b9023e5546b239cacb2aaa3c76df3b73c3de6f97500fea5e27a0db9827002a19'),
    ('8a7e37b76fce5621e649e260dbcfcec7ce2f9a055ca09a4f1ebaf5ca74a739c2',
     'c524077b0c23006f28fc06760a5b5ab37eee67287b5329e84a34b0a8bd599b4a'),
    ('5d8053b40ff33246fdbcc38548db84032c6bb647b4b88b6646d9cf6b73a5006c',
     'f0925a8653c5902c5a4d78a2053365382ad7d05be7f059abe19c2004ffc5dc59'),
)


def require(ok, why):
    if not ok:
        raise ValueError(why)


def pinned(path, pin, *, binary=False):
    raw = path.read_bytes()
    if not binary:
        raw = raw.replace(b'\r\n', b'\n')
    require(sha256(raw).hexdigest() == pin, path.name)
    return raw


def source(t):
    require(type(t) is int and 0 <= t < 3, 'dev only')
    name = f'pick_up_the_{DEV[t]}_and_place_it_in_the_basket'
    bddl = LIB / 'bddl_files/libero_object' / (name + '.bddl')
    blob = LIB / 'init_files/libero_object' / (name + '.pruned_init')
    text = pinned(bddl, PINS[t][0]).decode()
    slots = {j: re.findall(r'\(On ' + obj + r'_1 (floor_\w+)\)', text) for j, obj in enumerate(DEV)}
    require(slots[t] == ['floor_target_object_region'], 'source target')
    others = [j for j in ((t + 1) % 3, (t + 2) % 3) if slots[j]]
    require(others and others[0] == PAIRS[t] and len(slots[others[0]]) == 1, 'pair drift')
    regions = parse_regions(parse_bddl_sections(text)[':regions'], {'floor'})
    boxes = [regions[slots[j][0]] for j in (t, others[0])]
    shape, states, bad = load_pruned_init_stdlib(pinned(blob, PINS[t][1], binary=True))
    require(not bad and shape == (50, 110), 'dev state archive')
    return name, boxes, states


def grid():
    result = {}
    for t in range(3):
        _, _, states = source(t)
        for i, row in enumerate(states):
            result[t, i] = sha256(struct.pack('<110d', *row)).hexdigest()
    require(len(set(result.values())) == len(result) == 150, 'source duplication')
    selected = {(t, i): result[t, i] for t in range(3) for split in SPLITS.values() for i in split}
    core = json.loads(pinned(SHARED / 'vla-diag-four-suite-core-probes/manifest_vla_diag_core_v1.json',
                             '8fd71c1da21d201215eada5bb64d7fe5bd855707df24a4a3e6bc2570872bf745'))
    old = json.loads(pinned(HERE / 'dev_pairing.json',
                            'a8f6d1ae6eb8fa1ca99fe197a5c0eb2a3ea39dc22db3949f0d8f0cf59160acef'))
    keys = {(r['suite_task_index'], r['init_index']) for r in core['episodes'] if r['suite'] == 'libero_object'}
    keys.update((t, i) for rows in old['rows'].values() for t, i, _, _ in rows)
    require(len(selected) == 90 and selected.keys().isdisjoint(keys), 'source overlap')
    return selected


# One compact observable record per attempted teacher execution. First four
# columns are the stable choice, then times (one-based; null when absent).
FIELDS = ('first', 'held', 'lifted', 'carried', 'settled', 'strict', 'partner_clear',
          'other_run3', 'followed', 'strict20')


def reasons(cell, target):
    r = dict(zip(FIELDS, cell, strict=True))
    require(target in ('A', 'B') and r['first'] in ('A', 'B', 'other', 'none'), 'identity')
    times = [r[k] for k in ('held', 'lifted', 'carried')]
    require(all(t is None or (type(t) is int and 1 <= t <= 235) for t in times), 'event time')
    require(all(b is None or (a is not None and a <= b) for a, b in zip(times, times[1:])), 'event order')
    require((r['first'] != target or times[0] is not None) and
            (r['first'] != 'none' or times[0] is None), 'first vs held')
    require(type(r['settled']) is int and 0 <= r['settled'] <= 48, 'release window')
    require(all(type(r[k]) is bool for k in FIELDS[5:9]) and r['strict'] == (r['settled'] >= 10), 'flags')
    require(type(r['strict20']) is bool if r['followed'] else r['strict20'] is None, 'follow-up')
    failures = {'first_not_target': r['first'] != target, 'no_lift': times[1] is None,
                'no_carry': times[2] is None, 'not_strict': not r['strict'],
                'partner_inside': not r['partner_clear'], 'other_run3': r['other_run3']}
    return [k for k, fail in failures.items() if fail]


def summarize(groups):
    expected = grid()
    counts = {}
    starts = set()
    for g in groups:
        t, i = g['task'], g['init']
        require(type(t) is int and type(i) is int and (t, i) in expected, 'unexpected or repeated key')
        require(g['source'] == expected.pop((t, i)) and set(g['layouts']) == set(LAYOUTS), 'source or layout')
        split, = [k for k, ids in SPLITS.items() if i in ids]
        res = counts.setdefault(f'{t}:{split}', dict(n=0, attempted=0, eligible=[], rejected_layouts=0,
                                                       cell_pass=Counter(), flags=Counter(), followed=0, strict20=0))
        res['n'] += 1
        passed = 0
        for layout, data in g['layouts'].items():
            if data['verdict'] != 'pass':
                require(set(data) == {'verdict'} and set(data['verdict'].split('|')) <=
                        {'goal', 'contact', 'drift'}, 'layout rejection')
                res['rejected_layouts'] += 1
                continue
            h1, h2 = data['starts']
            require(re.fullmatch('[0-9a-f]{64}', h1) and h1 == h2 and h1 not in starts, 'start mismatch or reuse')
            starts.add(h1)
            require(set(data['cells']) == {'A', 'B'}, 'incomplete pair')
            for target, cell in data['cells'].items():
                failures = reasons(cell, target)
                res['attempted'] += 1
                res['flags'].update(failures)
                res['followed'] += int(cell[-2])
                res['strict20'] += int(cell[-1] is True)
                res['cell_pass'][layout + '_' + target] += int(not failures)
                passed += int(not failures)
        if passed == 4:
            res['eligible'].append(i)
    require(not expected, 'incomplete grid')
    for r in counts.values():
        r['eligible'].sort()
        require(r['attempted'] + 2 * r['rejected_layouts'] == 4 * r['n'], 'accounting')
    enough = len({tuple(sorted(p)) for p in enumerate(PAIRS)}) == 3 and all(
        len(counts[f'{t}:{s}']['eligible']) >= m for t in range(3)
        for s, m in (('train_pool', 8), ('validation_pool', 4)))
    return dict(schema='dev-home-v1', fields=list(FIELDS), pair_b_by_task=list(PAIRS), counts=counts,
                minimum_pair_count_met=enough, policy_evaluated=False, training_authorized=False)


def check(doc):
    rebuilt = summarize(doc['groups'])
    require(rebuilt == doc['summary'], 'summary mismatch')
    return rebuilt


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('report', type=Path, nargs='?', default=HERE / 'dev_home.json')
    ap.add_argument('--inputs-only', action='store_true')
    args = ap.parse_args()
    if args.inputs_only:
        print(len(grid()), 'distinct pairs of dev source and init; no Core or 06a source-key overlap')
    else:
        print(json.dumps(check(json.loads(args.report.read_bytes())), indent=2, sort_keys=True))
