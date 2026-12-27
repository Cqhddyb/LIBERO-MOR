"""Reconstruct release, reporting and inheritance evidence for all registered Exam forks."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path

from exam111 import frozen, host, physics, validate
from freeze111 import HERE, encode, live, need, parent, sha, write
import card107 as prior
from vla_diag_rua_practice import practice_effects

PILOT = 'ccd359b77141c286dc4be5e47c549a67f6ddcfebaf1e31d2c4f3bd9af201628f'


def score(rows, branches):
    def paired(subset):
        return [parent.release_forks.reason(a, b) for a, b in zip(subset[::2], subset[1::2], strict=True)]
    eligibility = paired(rows)
    conditions = [(a['key'], b['key'], status == 'eligible')
                  for a, b, status in zip(rows[::2], rows[1::2], eligibility, strict=True)]
    arms = {}
    for name, subset in branches.items():
        need(paired(subset) == eligibility, 'release opportunities changed')
        arms[name] = [prior.observation(orig, r) for orig, r in zip(rows, subset, strict=True)]
    return dict(eligibility=dict(Counter(eligibility)), **practice_effects(conditions, arms))


def summary(doc):
    schedule, parents = frozen.checked()
    need(set(doc) == {'records', 'gates', 'protocol', 'frozen'} and doc['protocol'] == frozen.PROTOCOL and
         schedule == physics.DOC and doc['frozen'] == frozen.PIN, 'wrong registry')
    records = doc['records']
    need(len(records) == 96 and set(doc['gates']) == {r['gate'] for r in records}, 'missing or extra trial/gate')
    for key, gate in doc['gates'].items():
        host.verify_gate(gate)
        need(key == sha(encode(gate)), 'changed inference gate')
    need(sha(encode([r['row'] for r in records[:8]])) == PILOT, 'pilot changed')
    exam = parents[8:]
    branches = dict(none=exam, **{a: [] for a in frozen.CONDITIONS})
    meters, calls, costs = set(), [], {}
    for i, (job, item) in enumerate(zip(schedule['jobs'], records, strict=True)):
        group = branches[job['condition']]
        need(job['index'] == 16+len(group), 'missing, reordered or duplicated fork')
        row = validate(i, item, exam[len(group)])
        group.append(row)
        calls.extend(item['queries'])
        meters.update((row['key'], m['call_id']) for m in item['trace']['model_usage']['by_source']['gateway'])
    need(len(meters) == len(calls) == 192 and len({r['trace']['manifest_sha256'] for r in records}) == 1,
         'meter or policy identity changed')
    counts = dict(Counter(q['note'] for q in calls))
    need(counts == {v['digest']: 48 for v in schedule['notes'].values()}, 'unequal practice delivery')
    for arm in frozen.CONDITIONS:
        costs[arm] = parent.clocks([r for j, r in zip(schedule['jobs'], records, strict=True) if j['condition'] == arm])
    cost = parent.clocks(records)
    cost.update(prefix_ticks=96*240, live_ticks=96*40, prefix_lookups=192, note_reads=counts, by_arm=costs)
    need(cost['control_steps'] == 96*280 and cost['model_calls'] == 192, 'unbound control cost')
    evidence = score(exam, branches)
    # Preserve both directions: a gain on one object must not hide a loss on the other.
    strata = {}
    for item in (0, 1):
        idx = [j for j in range(24) if parent.PLAN[j+16].item == item]
        subset = {k: [v[j] for j in idx] for k, v in branches.items()}
        name = frozen.wire.OPTIONS[0][item]
        strata[name] = score(subset['none'], subset)['arms']
    cells = []
    for j, r in enumerate(exam):
        outcomes = {k: dict(action=live.words(v[j])[2], answer=live.words(v[j])[3], strict=prior.strict(v[j]))
                    for k, v in branches.items()}
        cells.append(dict(parent=r['key'], init=r['init'], goal=r['goal'], fault=r['fault'], outcomes=outcomes))
    return dict(protocol=frozen.PROTOCOL, frozen=frozen.PIN, ledger=sha(encode(doc)+b'\n'),
                official_aspire=False, new_full_autonomous_trials=0, conditional_continuations=96,
                reused_baselines=24, reused_practice=8, exam_layouts=3, scene_graphs=1,
                cost=cost, **evidence, by_requested_object=strata, conditions=cells)


def export(source):
    need(not list(source.glob('*.pending')) and len(list(source.glob('*.json'))) == 96, 'incomplete run')
    doc = dict(protocol=frozen.PROTOCOL, frozen=frozen.PIN,
               records=[json.loads((source/f'{i:02d}.json').read_bytes()) for i in range(96)],
               gates={p.stem: json.loads(p.read_bytes()) for p in source.glob('*.gate')})
    data = encode(doc)+b'\n'
    need(not any(t in data for t in (b'/data/', b'/home/', b'\\', b'http:', b'https:', b'base64')), 'private data')
    report = summary(doc)
    need(not (HERE/'card.json').exists(), 'already published')
    with (HERE/'branches.json.gz').open('xb') as f:
        f.write(gzip.compress(data, mtime=0))
    write(HERE/'card.json', report)


def check():
    payload = gzip.decompress((HERE/'branches.json.gz').read_bytes())
    report = summary(json.loads(payload))
    need(sha(payload) == report['ledger'] and encode(report)+b'\n' == (HERE/'card.json').read_bytes().replace(b'\r\n', b'\n'),
         'changed ledger or score')
    return report


def display(report):
    def fmt(r):
        return f"{r['n']}/{r['d']}" if r['d'] else 'NA'
    print('111 | Matched source and practice feedback; 96 live suffixes, 24 shared baselines. Not official ASPIRE.')
    for k in ('none', 'same_masked', 'same_shown', 'other_masked', 'other_shown'):
        p = report['arms'][k]
        print(k, '| normal strict', fmt(p['normal_strict']), '| fault strict', fmt(p['fault_strict']),
              '| normal retries', fmt(p['normal_retries']),
              '| appropriate both', fmt(p['both_appropriate']), '| verified DONE', fmt(p['reporting']['verified_done']),
              '| false DONE / DONE', fmt(p['reporting']['false_done_among_done']))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--export', type=Path)
    args = ap.parse_args()
    if args.export:
        export(args.export)
    display(check())
