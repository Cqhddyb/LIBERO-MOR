"""Independent arithmetic witness for the complete, no-NC Core examples (standard library).

Reads compact columns and the pinned manifest only. The enclosing acceptance check
separately verifies the file pins, adapter, handovers and production card hashes.
This does not infer missing observations or certify a simulator run.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
MANIFEST = HERE.parent/'vla-diag-four-suite-core-probes/manifest_vla_diag_core_v1.json'
PIN = 'dfc176704701903435cc9c47ed66ec99d04c0229c9110f900c468bea7d382c84'
CELLS = ('s0', 'C2_rebind', 'C1_spatial', 'C1C2_swapped_B')
SLIP = 'C3b_grasp_slip'
COLUMNS = {
    'score': 'strict relaxed other_run3 touch_first grasp_first goal_first strict_first goal_maintained '
             'terminal_contact_steps strict20'.split(),
    'first': ['first_grasp_label', 'first_grasp_instance', 'first_grasp_step'],
    'extra': {SLIP: ['c3b_trigger_step', 'c3b_confirmed_drop', 'c3b_regrasp_after_drop', 'c3b_relift_after_drop'],
              'C5b_subgoal_interrupt': ['c5b_trigger_step', 'c5b_sg1_undo', 'c5b_recontact_loopback']},
    'C2_rebind': ['shortcut_strict'],
}


def require(ok, reason):
    if not ok:
        raise ValueError('Independent Core count: ' + reason)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def manifest():
    raw = json.loads(MANIFEST.read_bytes())
    require(raw.pop('manifest_sha256') == PIN == hashlib.sha256(canonical(raw)).hexdigest(), 'manifest')
    return raw['episodes']


def index(doc):
    meta = doc['run']
    require(doc['schema'] == 'external-core-receipts-v2' and meta['manifest_sha256'] == PIN and
            meta['split'] == 'core' and meta['nc'] == {} and meta['official'] is False, 'wrong panel')
    require(all(doc['fields'][k] == expected for k, expected in COLUMNS.items()), 'column schema')
    episodes = manifest()
    require(len(episodes) == len(doc['rows']) == doc['exact_cpu'] == 560, 'incomplete panel')
    groups = defaultdict(dict)
    for pos, *values in doc['rows']:
        require(type(pos) is int and 0 <= pos < 560, 'index')
        e = episodes[pos]
        p = e['probe']
        key = (e['task_uid'], e['init_index'])
        require(key not in groups[p], 'duplicate trial')
        fields = COLUMNS['score'] + COLUMNS['first'] + COLUMNS['extra'].get(p, []) + COLUMNS.get(p, [])
        row = dict(zip(fields, values, strict=True))
        require(all(type(row[k]) is bool for k in ('strict', 'other_run3', 'goal_maintained')), 'score flags')
        t, horizon = row['strict_first'], e['max_steps']
        require(t is None or type(t) is int and 10 <= t <= horizon, 'first strict step')
        require(row['strict'] == (row['goal_maintained'] and not row['terminal_contact_steps']) and
                (not row['strict'] or t is not None), 'terminal window')
        eligible = t is not None and t <= horizon - 20
        require(type(row['strict20']) is bool if eligible else row['strict20'] is None, 'follow-up censoring')
        row['target'] = e['primary_targets'][0]
        groups[p][key] = row
    require(hashlib.sha256(canonical(doc['rows'])).hexdigest() == doc['ordered_rows_sha256'], 'rows digest')
    return groups


def fraction(hits, eligible):
    n = len(eligible)
    k = len(hits & eligible)
    return {'k': k, 'n': n, 'rate': round(k / n, 6) if n else None}


def recover(rows, success):
    for row in rows.values():
        require(all(type(row[k]) is bool for k in COLUMNS['extra'][SLIP][1:]), 'drop flags')
    trigger = {i for i, r in rows.items() if r['c3b_trigger_step'] is not None}
    dropped, grasped, lifted = ({i for i, r in rows.items() if r[k]} for k in COLUMNS['extra'][SLIP][1:])
    require(lifted <= grasped <= dropped <= trigger <= rows.keys(), 'drop chain')
    return dict(n=len(rows), not_triggered=len(rows.keys() - trigger), triggered_unconfirmed=len(trigger - dropped),
                confirmed_given_trigger=fraction(dropped, trigger), regrasp_given_confirmed=fraction(grasped, dropped),
                relift_given_regrasp=fraction(lifted, grasped), strict_given_relift=fraction(success, lifted),
                strict_given_confirmed=fraction(success, dropped), confirmed_strict_without_relift=len((dropped & success) - lifted),
                strict_all=fraction(success, rows.keys()))


def quartets(groups, keys):
    patterns = Counter()
    first = {name: dict(strict=0, not_strict=0) for name in ('target', 'partner', 'other', 'none')}
    for key in keys:
        rows = [groups[cell][key] for cell in CELLS]
        a, b, a2, b2 = [r['target'] for r in rows]
        require(a != b and (a, b) == (a2, b2), 'A/B targets')
        identities = {a: 'A', b: 'B', None: 'none'}
        # Use physical instance identity, not the role label in a rebound request.
        symbols = [identities.get(r['first_grasp_instance'], 'other') for r in rows]
        word = ''.join(symbols)
        pattern = word if word in ('ABAB', 'ABBA', 'AABB', 'BBAA', 'AAAA', 'BBBB') else (
            'no_grasp' if symbols == ['none'] * 4 else 'mixed_or_partial')
        patterns[pattern] += 1
        for r, actual in zip(rows[2:], symbols[2:], strict=True):
            category = actual
            if actual in ('A', 'B'):
                category = 'target' if r['first_grasp_instance'] == r['target'] else 'partner'
            first[category]['strict' if r['strict'] else 'not_strict'] += 1
    return dict(quartets=len(keys), swapped_trials=2*len(keys), signatures=dict(patterns), first_grasp=first)


def target_events(groups, keys, requests):
    """Convert verified first identities and strict endpoints to independent target-level flags."""
    events = {}
    for i in keys:
        for j, letter in enumerate('AB'):
            row = {layout: groups[cells[j]][i] for layout,cells in requests.items()}
            require(row['original']['target'] == row['swapped']['target'], 'changed target across layouts')
            events[i,letter] = {(layout,metric): value for layout,r in row.items() for metric,value in
                                [('strict', r['strict']), ('first', r['first_grasp_instance'] == r['target'])]}
    return events


def check_target_changes(before, after, report):
    require(before.keys() == after.keys() and before, 'unmatched target keys')
    def block(ids):
        out = dict(n=len(ids))
        for metric in ('first', 'strict'):
            def groups(layout):
                a,b = ({k for k in ids if data[k][layout,metric]} for data in (before,after))
                return {'00':ids-a-b, '01':b-a, '10':a-b, '11':a&b}
            orig, swap = groups('original'), groups('swapped')
            out[metric] = dict(original_by_swapped={i:{j:len(x & y) for j,y in swap.items()} for i,x in orig.items()},
                original_given_swap_gain={i:fraction(x, swap['01']) for i,x in orig.items()})
        return out
    strata = defaultdict(set)
    for key in before:
        strata[str(key[0][0])].add(key)
    expected = dict(all=block(set(before)), by_source={k:block(ids) for k,ids in strata.items()})
    require(canonical(report) == canonical(expected), 'target transition cells')


def binding_sets(doc):
    """Reconstruct each layout by set intersections, without reading card signatures."""
    groups = index(doc)
    keys = set(groups[CELLS[-1]])
    require(len(keys) == 25 and all(keys <= groups[p].keys() for p in CELLS), 'binding grid')
    return layout_sets(groups, keys, {'original': CELLS[:2], 'swapped': CELLS[2:]})


def layout_sets(groups, keys, requests):
    """Pure set arithmetic; each caller must first verify its own grid and target coding."""
    categories, flags, margins = {}, {}, {}
    for layout, (p, q) in requests.items():
        first = {(r, i): groups[r][i]['first_grasp_instance'] for r in (p, q) for i in keys}
        a = {j for j, obj in first.items() if obj == groups[p][j[1]]['target']}
        b = {j for j, obj in first.items() if obj == groups[q][j[1]]['target']}
        missing = {j for j, obj in first.items() if obj is None}
        require(not (a & b or (a | b) & missing), 'ambiguous targets')
        other = first.keys() - a - b - missing
        classes = {word: {i for i in keys if (p, i) in left and (q, i) in right}
                   for word, left, right in [('AA', a, a), ('AB', a, b), ('BA', b, a), ('BB', b, b)]}
        classes['unresolved'] = {i for r, i in missing | other}
        categories[layout] = classes
        margins[layout] = (a, b, p, q, missing, other)
        flags[layout+'_first'] = classes['AB']
        flags[layout+'_strict'] = {i for i in keys if groups[p][i]['strict'] and groups[q][i]['strict']}
        flags[layout+'_joint'] = classes['AB'] & flags[layout+'_strict']
    for suffix in ('_first', '_strict', '_joint'):
        flags['four'+suffix] = flags['original'+suffix] & flags['swapped'+suffix]
    return keys, categories, flags, margins, target_events(groups, keys, requests)


def check_binding(doc, report, before=None):
    sets = binding_sets(doc)
    earlier = None
    if before is not None:
        prior, _, earlier, _, prior_events = binding_sets(before)
        require(prior == sets[0], 'unmatched binding keys')
        check_target_changes(prior_events, sets[-1], report['target_changes'])
    check_cells(report, sets, [5]*5, earlier)


def check_cells(report, sets, sizes, earlier=None):
    keys, classes, flags, margins, _ = sets
    strata = {task: {i for i in keys if i[0] == task} for task, _ in keys}
    require(sorted(map(len, strata.values())) == sizes and strata.keys() == report['by_source'].keys(),
            'binding strata')
    for task, ids in [(None, keys), *strata.items()]:
        layouts = {}
        for layout, cells in classes.items():
            a, b, p, q, missing, other = margins[layout]
            trials = {(r, i) for r in (p, q) for i in ids}
            correct = {j for j in trials if j in (a if j[0] == p else b)}
            layouts[layout] = dict(classes={k: len(v & ids) for k, v in cells.items()},
                changed_ab=fraction(cells['AB'] | cells['BA'], ids), requested=fraction(correct, trials),
                contains_none=len({i for r, i in missing} & ids), contains_other=len({i for r, i in other} & ids))
        matrix = {x: {y: len(ids & left & right) for y, right in classes['swapped'].items()}
                  for x, left in classes['original'].items()}
        expected = dict(quartets=len(ids), layouts=layouts, original_by_swapped=matrix,
                        outcomes={name: fraction(hits, ids) for name, hits in flags.items()})
        if earlier is not None:
            expected['paired'] = {}
            for name, current in flags.items():
                prev, now = earlier[name] & ids, current & ids
                expected['paired'][name] = dict(n=len(ids), both=len(prev & now), neither=len(ids-prev-now),
                    before_only=len(prev-now), after_only=len(now-prev), delta=(len(now)-len(prev))/len(ids),
                    before=fraction(prev, ids), after=fraction(now, ids))
        actual = report['all'] if task is None else report['by_source'][task]
        require(canonical(expected) == canonical(actual), 'binding cells: ' + str(task))


def count(doc):
    groups = index(doc)
    success = {p: {i for i, r in rows.items() if r['strict']} for p, rows in groups.items()}
    clean = success['s0']
    tasks = Counter(task for task, start in groups['s0'])
    require(len(tasks) == 20 and set(tasks.values()) == {5}, 'clean grid')
    hits = {task: sum(t == task for t, start in clean) for task in tasks}
    data = dict(clean_hits_by_task=hits, tasks_at_least_1_to_5=[sum(n >= k for n in hits.values()) for k in range(1, 6)],
                paired_vs_s0={})
    by_probe, other = {}, {}
    for p, rows in groups.items():
        keys, ok = rows.keys(), success[p]
        require(keys <= groups['s0'].keys(), 'unknown clean anchor')
        if p != 's0':
            data['paired_vs_s0'][p] = dict(both=len(clean & ok), gained=len(ok-clean),
                                           lost=len((keys & clean)-ok), neither=len(keys-clean-ok))
        reached = {i for i, r in rows.items() if r['strict_first'] is not None}
        followed = {i for i, r in rows.items() if r['strict20'] is not None}
        passed = {i for i, r in rows.items() if r['strict20'] is True}
        by_probe[p] = dict(n=len(keys), strict=fraction(ok, keys), strict_streak_then_terminal_loss=len(reached-ok),
                           strict20_given_followed=fraction(passed, followed), strict20_then_terminal_loss=len(passed-ok))
        other[p] = sum(r['other_run3'] for r in rows.values())
    by_probe[SLIP]['recovery'] = recover(groups[SLIP], success[SLIP])
    keys = set.intersection(*(set(groups[p]) for p in CELLS))
    require(len(keys) == 25 and keys == groups[CELLS[-1]].keys(), 'quartet grid')
    data['binding'] = dict(all=quartets(groups, keys),
                           both_original_strict=quartets(groups, keys & clean & success['C2_rebind']))
    return dict(diagnostics=data, stages=by_probe, other_run3=other)


def check(doc, card, stages):
    audit = count(doc)
    for k, value in audit['diagnostics'].items():
        actual = card['diagnostics'][k]
        if k == 'binding':
            actual = {group: actual[group] for group in value}
        require(canonical(actual) == canonical(value), k)
    for p, fields in audit['stages'].items():
        for k, value in fields.items():
            require(canonical(stages['by_probe'][p][k]) == canonical(value), f'{p}.{k}')
        probe = card['probes'][p]
        require((probe['n_episodes'], probe['k_strict'], probe['k_other_run3']) ==
                (fields['n'], fields['strict']['k'], audit['other_run3'][p]), p + '.card')
    return hashlib.sha256(canonical(audit)).hexdigest()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('panel', choices=['03', '05d', '09b'], nargs='?', default='03')
    args = parser.parse_args()
    path = {'03': 'external_core.json', '05d': 'motion_core.json', '09b': 'policy_changes.json'}[args.panel]
    evidence = json.loads((HERE/path).read_bytes())
    if args.panel == '09b':
        require(set(evidence['policies']) == {'zero', 'A0D0', 'A0D1'}, 'policy panel')
        out = {name: count(record['base']) for name, record in evidence['policies'].items()}
    else:
        out = count(evidence if args.panel == '03' else evidence['base'])
    print(json.dumps(out, indent=2, sort_keys=True, allow_nan=False))
