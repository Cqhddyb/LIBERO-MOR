"""Independent standard-library recount of 03 matched sensor outcomes.

Use the original sensors command for new runs. This inspects a verified public
projection, not the original trajectories or an independent simulation.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from core_recount import canonical, index, manifest, require as need

SCHEMA = 'vla-diag-matched-retention-v1'
CONTRASTS = {
    'C4a': ('C4a_exo_bg_ctrl', 'C4a_exo_target_occl'),
    'C4c': ('s0', 'C4c_proprio_offset'),
    'C4b': ('s0', 'C4b_wrist_blackout'),
}
EVENTS = ('strict', 'ever_strict', 'later_loss', 'retained_given_both_strict20')


def fraction(k: int, n: int) -> dict:
    need(0 <= k <= n, 'Invalid fraction')
    return dict(k=k, n=n, rate=round(k / n, 6) if n else None)


def four_cell(pairs):
    cells = Counter(pairs)
    both, control_only = cells[True, True], cells[True, False]
    intervention_only, neither = cells[False, True], cells[False, False]
    n = sum(cells.values())
    need(both + control_only + intervention_only + neither == n, 'Four-cell mismatch')
    return dict(n=n, both=both, control_only=control_only,
                intervention_only=intervention_only, neither=neither,
                control=fraction(both + control_only, n),
                intervention=fraction(both + intervention_only, n),
                delta=(intervention_only - control_only) / n if n else None)


def counts(pairs):
    # index() verifies strict_first + 20 <= horizon iff strict20 is a boolean.
    return dict(strict=four_cell((a['strict'], b['strict']) for a, b in pairs),
                ever_strict=four_cell((a['strict_first'] is not None, b['strict_first'] is not None)
                                      for a, b in pairs),
                later_loss=four_cell((a['strict_first'] is not None and not a['strict'],
                                      b['strict_first'] is not None and not b['strict']) for a, b in pairs),
                retained_given_both_strict20=four_cell((a['strict'], b['strict']) for a, b in pairs
                                                       if a['strict20'] is True and b['strict20'] is True))


def contrast(design, observed, control, intervention, nc=()):
    # Use the planned intersection, never the union of the two observed sides.
    eligible = design[intervention].keys()
    need(eligible <= design[control].keys(), 'missing planned control')
    coverage = dict(planned=len(eligible), outside_control=len(design[control].keys() - eligible),
                    missing=0, unmatched_handover=0, nc=0, matched=0)
    sources = defaultdict(list)
    for key in sorted(eligible):
        left, right = design[control][key], design[intervention][key]
        need(all(left[k] == right[k] for k in ('task_uid', 'suite', 'init_index', 'seed', 'max_steps',
                                                 'primary_targets', 'instruction')), 'mismatched request')
        group = sources[left['task_uid']]
        ids = (left['episode_id'], right['episode_id'])
        if any(i in nc for i in ids):
            coverage['nc'] += 1
        elif any(i not in observed for i in ids):
            coverage['missing'] += 1
        else:
            (ha, a), (hb, b) = (observed[i] for i in ids)
            need(all(re.fullmatch('[0-9a-f]{64}', h) for h in (ha, hb)), 'invalid handover')
            if ha != hb:
                coverage['unmatched_handover'] += 1
                continue
            group.append((a, b))
            coverage['matched'] += 1
    return dict(control=control, intervention=intervention, coverage=coverage,
                events=counts([pair for group in sources.values() for pair in group]),
                by_source={uid: counts(group) for uid, group in sources.items()})


def project(doc):
    groups = index(doc)
    starts = doc['handover_by_index']
    binding = [starts, doc['non_timing_ledger_sha256'], doc['run']]
    need(hashlib.sha256(canonical(binding)).hexdigest() == doc['bindings_sha256'], 'handover binding')
    design, observed = defaultdict(dict), {}
    for e, h in zip(manifest(), starts, strict=True):
        probe = e['probe']
        design[probe][e['pair_group_id']] = e
        observed[e['episode_id']] = h, groups[probe][e['task_uid'], e['init_index']]
    return dict(schema=SCHEMA, card_sha256=doc['card_sha256'], official=False,
                contrasts={k: contrast(design, observed, *pair) for k, pair in CONTRASTS.items()})


def check(doc, sensors):
    """Compare every published C4 retention table, including zero-opportunity sources."""
    report = project(doc)
    need(report['card_sha256'] == sensors['card_sha256'] and sensors['split'] == 'core'
         and sensors['contrasts'].keys() == CONTRASTS.keys(), 'sensor identity')
    names = dict(control='before', intervention='after', control_only='before_only', intervention_only='after_only')
    for label, entry in report['contrasts'].items():
        source = sensors['contrasts'][label]
        need(entry['coverage']['matched'] == entry['coverage']['planned'] == 40 and
             len(entry['by_source']) == 8 and entry['by_source'].keys() == source['by_task'].keys() and
             source['status'] == 'evaluated' and source['control'] == entry['control'] and
             source['intervention'] == entry['intervention'], 'incomplete sensor grid')
        for key, events in {'all': entry['events'], **entry['by_source']}.items():
            actual = source['all'] if key == 'all' else source['by_task'][key]
            need(actual['n'] == events['strict']['n'] == (40 if key == 'all' else 5), 'source coverage')
            for event in EVENTS:
                metric = 'loss_after_strict_all' if event == 'later_loss' else event
                expected = {names.get(k, k): v for k, v in events[event].items()}
                need(canonical(expected) == canonical(actual[metric]), f'{label}.{key}.{event}')
    return hashlib.sha256(canonical(report)).hexdigest()


def markdown(report):
    def cell(x):
        return f"{x['k']}/{x['n']}" if x['n'] else 'No opportunity'

    lines = ['# Matched retention audit', '', 'These contrasts reuse starts and are not causal effects. '
             'Loss counts use all matched starts. The last row uses only joint strict20 passes.']
    for name, group in sorted(report['contrasts'].items()):
        info = group['coverage']
        lines += ['', f"## {name}: `{group['control']}` to `{group['intervention']}`", '',
                  f"Matched {info['matched']}/{info['planned']}; missing {info['missing']}; "
                  f"handover mismatch {info['unmatched_handover']}; NC {info['nc']}. "
                  f"Control starts outside design: {info['outside_control']}.", '',
                  '| Event | Control | Intervention | Both | Control only | Intervention only | Neither |',
                  '|---|---:|---:|---:|---:|---:|---:|']
        for event in EVENTS:
            v = group['events'][event]
            lines.append(f"| {event} | {cell(v['control'])} | {cell(v['intervention'])} | {v['both']} | "
                         f"{v['control_only']} | {v['intervention_only']} | {v['neither']} |")
    return '\n'.join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--markdown', action='store_true')
    args = parser.parse_args()
    raw = (HERE/'external_core.json').read_bytes()
    need(hashlib.sha256(raw).hexdigest() == '18bd9dbf4eea0400acab71f7468aa215e7835be95550e07372f37002081043af',
         '03 file changed')
    report = project(json.loads(raw))
    print(markdown(report) if args.markdown else json.dumps(report, sort_keys=True, indent=2, allow_nan=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
