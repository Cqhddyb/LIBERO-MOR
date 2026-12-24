"""09c: recount matched Core comparisons without importing the policy or card code."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from core_recount import PIN, SLIP, canonical, fraction, index, manifest, require

PAIRS = (('zero', 'A0D0'), ('zero', 'A0D1'), ('A0D0', 'A0D1'))
SWAP = 'C1C2_swapped_B'


def digest(data):
    return hashlib.sha256(canonical(data)).hexdigest()


def read_events(doc):
    groups = index(doc)
    starts = doc['handover_by_index']
    require(len(starts) == 560 and all(re.fullmatch('[0-9a-f]{64}', x) for x in starts)
            and digest([starts, doc['non_timing_ledger_sha256'], doc['run']]) == doc['bindings_sha256'],
            'handover bindings')
    # A clean anchor is (source, start), not an offset into a particular probe's rows.
    design = manifest()
    anchors = {e['pair_group_id']: (e['task_uid'], e['init_index']) for e in design if e['probe'] == 's0'}
    require(len(anchors) == 100 and len(groups) == 12, 'clean anchors')
    for e in design:
        key = e['task_uid'], e['init_index']
        require(anchors[e['pair_group_id']] == key, 'source anchor')
        r = groups[e['probe']][key]
        # Unlike the identity-only quartet signature, a simultaneous grasp labelled
        # 'other' is not evidence for a unique member of the requested set.
        r['requested'] = (r['first_grasp_step'] is not None and r['first_grasp_label'] != 'other'
                          and r['first_grasp_instance'] in e['primary_targets'])
    out = {}
    for probe, rows in groups.items():
        strict = {k for k, r in rows.items() if r['strict']}
        reached = {k for k, r in rows.items() if r['strict_first'] is not None}
        out[probe] = dict(ids=set(rows), strict=strict, ever_strict=reached, loss_after_strict_all=reached-strict,
            passed={k for k, r in rows.items() if r['strict20'] is True},
            other_run3={k for k, r in rows.items() if r['other_run3']},
            requested_first={k for k, r in rows.items() if r['requested']},
            terminal_goal_with_contact={k for k, r in rows.items() if r['goal_maintained']} - strict)
    slip = groups[SLIP]
    out[SLIP].update(triggered={k for k, r in slip.items() if r['c3b_trigger_step'] is not None},
                     confirmed={k for k, r in slip.items() if r['c3b_confirmed_drop']},
                     regrasp={k for k, r in slip.items() if r['c3b_regrasp_after_drop']},
                     relift={k for k, r in slip.items() if r['c3b_relift_after_drop']})
    c = out[SLIP]
    require(c['relift'] <= c['regrasp'] <= c['confirmed'] <= c['triggered'], 'drop order')
    return out


def states(left, right, ids):
    return {'00': ids-left-right, '01': (ids & right)-left, '10': (ids & left)-right, '11': ids & left & right}


def transition(left, right, ids):
    cells = states(left, right, ids)
    gain, loss = len(cells['01']), len(cells['10'])
    return dict(n=len(ids), both=len(cells['11']), before_only=loss, after_only=gain, neither=len(cells['00']),
                before=fraction(left, ids), after=fraction(right, ids), delta=(gain-loss)/len(ids) if ids else None)


def coverage(left, right):
    tasks = Counter(t for t, i in left['ids'])
    require(len(tasks) == 20 and set(tasks.values()) == {5}, 'task starts')
    a, b = (Counter(t for t, i in side['strict']) for side in (left, right))
    levels = {str(k): transition({t for t in tasks if a[t] >= k}, {t for t in tasks if b[t] >= k}, set(tasks))
              for k in range(1, 6)}
    return dict(clean_initial_states_per_task=5, hits_before_after={t: [a[t], b[t]] for t in tasks},
                tasks_with_at_least=levels)


def recount(before, after):
    left, right = read_events(before), read_events(after)
    require(before['handover_by_index'] == after['handover_by_index'], 'mismatched handover')
    clean = states(left['s0']['strict'], right['s0']['strict'], left['s0']['ids'])
    probes = {}
    for p, a in left.items():
        b, ids = right[p], a['ids']
        require(ids == b['ids'], 'unmatched start')
        prev, curr = a['strict'], b['strict']
        entry = probes[p] = dict(before_status='evaluated', after_status='evaluated', common=len(ids),
            gained_given_previous_failure=fraction(curr, ids-prev), lost_given_previous_success=fraction(ids-curr, prev),
            retained_given_both_ever_strict=transition(prev, curr, a['ever_strict'] & b['ever_strict']),
            retained_given_both_strict20=transition(prev, curr, a['passed'] & b['passed']))
        for name in ('strict', 'ever_strict', 'loss_after_strict_all', 'terminal_goal_with_contact',
                     'other_run3', 'requested_first'):
            entry[name] = transition(a[name], b[name], ids)
        if p != 's0':
            local = states(prev, curr, ids)
            entry['probe_by_clean_before_after'] = {x: {y: len(s & anchors) for y, anchors in clean.items()}
                                                    for x, s in local.items()}
        if p == SLIP:
            common = a['confirmed'] & b['confirmed']
            entry['recovery'] = dict(triggered=transition(a['triggered'], b['triggered'], ids),
                confirmed=transition(a['confirmed'], b['confirmed'], ids),
                given_both_confirmed={k: transition(a[k], b[k], common) for k in ('regrasp', 'relift', 'strict')},
                before_strict_given_own_confirmed=fraction(prev, a['confirmed']),
                after_strict_given_own_confirmed=fraction(curr, b['confirmed']))

    def identity(doc):
        return dict(card_sha256=doc['card_sha256'], adapter=doc['run']['adapter'], nc={})

    return dict(schema='vla-diag-paired-changes-v1', official=False, split='core',
                cause='not_identified_by_behavior', manifest_sha256=PIN, before=identity(before), after=identity(after),
                common=560, before_only=0, after_only=0, by_probe=probes, task_coverage=coverage(left['s0'], right['s0']))


def check(before, after, report):
    calculated = recount(before, after)
    for p, expected in calculated['by_probe'].items():
        require(canonical(expected) == canonical(report['by_probe'].get(p)), 'comparison: ' + p)
    require(canonical(calculated) == canonical(report), 'comparison metadata or coverage')
    return digest(calculated)


def verify(panel, doc, report, prior=None):
    if panel == '05d':
        require(prior is not None and doc['arm'] == 'repeat' and
                prior['non_timing_ledger_sha256'] == doc['base']['non_timing_ledger_sha256'] and
                sorted(prior['rows']) == sorted(doc['base']['rows']), 'instrumentation repeat')
        return {'03-to-repeat': check(prior, doc['base'], report)}
    require(panel == '09b' and set(doc['policies']) == {'zero', 'A0D0', 'A0D1'} and
            set(report) == {a+'-to-'+b for a, b in PAIRS}, 'comparison panel')
    inputs = doc['policies']
    require(all(rec['arm'] == name for name, rec in inputs.items()), 'arm identity')
    pins = {a+'-to-'+b: check(inputs[a]['base'], inputs[b]['base'], report[a+'-to-'+b]) for a, b in PAIRS}
    require(pins == doc['comparisons_sha256'], 'comparison commitments')
    return pins


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('panel', choices=['03', '05d', '09b'])
    parser.add_argument('--report', type=Path, help='Comparison JSON; default stdin for 05d or 09b')
    args = parser.parse_args()
    prior = None
    if args.panel != '09b':
        source = (HERE/'external_core.json').read_bytes()
        require(hashlib.sha256(source).hexdigest() == '18bd9dbf4eea0400acab71f7468aa215e7835be95550e07372f37002081043af',
                '03 checksum')
        prior = json.loads(source)
    if args.panel == '03':
        if args.report:
            parser.error('03 is a self-comparison only')
        print(json.dumps(recount(prior, prior), sort_keys=True, indent=2, allow_nan=False))
        return
    path = HERE/('policy_changes.json' if args.panel == '09b' else 'motion_core.json')
    doc = json.loads(path.read_bytes())
    reports = json.loads(args.report.read_bytes() if args.report else sys.stdin.buffer.read())
    pins = verify(args.panel, doc, reports, prior)
    print(json.dumps(dict(matched_per_pair=560, comparison_sha256=pins, physics_repeated=False), sort_keys=True))


if __name__ == '__main__':
    main()
