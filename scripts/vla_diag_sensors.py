"""Within-policy, identical-start sensor contrasts on verified Core self-checks.

This is a descriptive sidecar, not a change to the terminal score or its denominator.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import re

from vla_diag_compare import event, outcomes, paired, verified
from vla_diag_motion import target_summary
from vla_diag_stages import fraction, need

CONTRASTS = {
    'C4a': ('C4a_exo_bg_ctrl', 'C4a_exo_target_occl'),
    'C4b': ('s0', 'C4b_wrist_blackout'),
    'C4c': ('s0', 'C4c_proprio_offset'),
}
STATES = ('never', 'lost', 'terminal')


def _state(e):
    return 'terminal' if e['strict'] else 'lost' if e['lost'] else 'never'


def _followup(records):
    followed = sum(r['followed'] for r in records)
    passed = sum(r['strict20'] for r in records)
    return dict(followed=followed, strict20_given_followed=fraction(passed, followed),
                lost_given_strict20=fraction(sum(r['strict20_then_lost'] for r in records), passed))


def _paths(row):
    targets = row['motion']['targets']
    need(len(targets) == len(row['primary_targets']) > 0, 'Unmatched motion targets')
    for t in targets:
        flags = target_summary(t, row['score']['horizon'])
        need(not any(a['forced_overlap'] or a['censored_by_shift'] for a in t['attempts']),
             'Unexpected mechanical intervention on a sensor trial')
        yield 'transport' in flags, 'carried_clear' in flags


def movement(rows):
    """Pair target occurrences in manifest order. An episode may contribute multiple targets."""
    targets, complete, endpoints = [], [], []
    for a, b in rows:
        need(a['primary_targets'] == b['primary_targets'], 'Motion identity mismatch')
        aligned = list(zip(_paths(a), _paths(b), strict=True))
        targets.extend(aligned)
        both = (all(x[1] for x, _ in aligned), all(y[1] for _, y in aligned))
        complete.append(both)
        endpoints.append((both[0] and a['score']['strict'], both[1] and b['score']['strict']))
    return dict(requested_targets=dict(
                    transport=paired((a[0], b[0]) for a, b in targets),
                    transport_and_clear3=paired((a[1], b[1]) for a, b in targets),
                    clear3_path_given_both_transport=paired((a[1], b[1]) for a, b in targets if a[0] and b[0])),
                episodes=dict(all_targets_with_path=paired(complete), all_paths_and_terminal=paired(endpoints)))


def summarize(rows, record_motion):
    events = [(event(a), event(b)) for a, b in rows]
    counts = Counter((_state(x), _state(y)) for x, y in events)
    matrix = {a: {b: counts[a, b] for b in STATES} for a in STATES}
    result = outcomes(events)
    final = result['strict']
    need(final['after_only'] == counts['never', 'terminal'] + counts['lost', 'terminal'] and
         final['before_only'] == counts['terminal', 'never'] + counts['terminal', 'lost'], 'Terminal cells')
    changes = {k: result[k]['after_only'] - result[k]['before_only']
               for k in ('ever_strict', 'loss_after_strict_all', 'strict')}
    need(changes['strict'] == changes['ever_strict'] - changes['loss_after_strict_all'], 'Retention identity')
    return dict(n=len(rows), state_table=matrix, intervention_minus_control_counts=changes,
                followup_control=_followup([a for a, b in events]),
                followup_intervention=_followup([b for a, b in events]),
                motion=movement(rows) if record_motion else None, **result)


def _index(rows, probe, spec, split):
    panel = {}
    for r in rows:
        if r['probe'] == probe:
            key = r['task_uid'], r['init_index']
            need(key not in panel, 'Duplicate sensor trial: ' + probe)
            panel[key] = r
    expected = 100 if probe == 's0' else 40
    if split == 'smoke':
        expected = int(probe == 's0')
    if spec['status'] != 'evaluated':
        need((split == 'smoke' and spec['status'] in ('NC', 'untested')) or
             (probe in ('C4b_wrist_blackout', 'C4c_proprio_offset') and spec['status'] == 'NC'),
             'Missing applicable sensor probe: ' + probe)
        expected = 0
    need(len(panel) == expected == spec['n_episodes'], 'Unexpected sensor coverage: ' + probe)
    return panel


def sensor_report(card, rows):
    """Inputs must first pass verified() or the corresponding public projection verification."""
    split = card['provenance']['split']
    need(split in ('core', 'smoke'), 'Unknown split')
    probes = card['probes']
    observed = any('motion' in r for r in rows)
    need(not observed or all('motion' in r for r in rows), 'Partial motion ledger')
    source = {p: _index(rows, p, probes[p], split) for p in sorted({p for pair in CONTRASTS.values() for p in pair})}
    eligible = source[CONTRASTS['C4a'][1]].keys()
    result = {}
    for name, (control, intervention) in CONTRASTS.items():
        left, right = source[control], source[intervention]
        spec = probes[intervention]
        data = result[name] = dict(control=control, intervention=intervention, status=spec['status'])
        if spec['status'] != 'evaluated':
            continue
        need(right.keys() == eligible and eligible <= left.keys(), 'Mismatched sensor grid')
        groups = defaultdict(list)
        for key in sorted(eligible):
            a, b = left[key], right[key]
            need(all(a[k] == b[k] for k in ('pair_group_id', 'suite', 'seed', 'instruction', 'primary_targets'))
                 and a['score']['horizon'] == b['score']['horizon'], 'Mismatched request: ' + name)
            h = a['handover_state_sha256']
            need(re.fullmatch('[0-9a-f]{64}', h) and h == b['handover_state_sha256'], 'Handover mismatch: ' + name)
            groups[key[0]].append((a, b))
        need(len(groups) == 8 and all(len(g) == 5 for g in groups.values()), 'Sensor source coverage')
        totals = summarize([pair for group in groups.values() for pair in group], observed)
        score = totals['strict']
        delta = 'paired_delta_vs_matched_bg_ctrl' if name == 'C4a' else 'paired_delta_vs_s0'
        need(score['after']['k'] == spec['k_strict'] and round(score['delta'], 6) == spec[delta],
             'Sensor contrast disagrees with the card: ' + name)
        data.update(all=totals, by_task={k: summarize(g, observed) for k, g in groups.items()})
    return dict(schema='vla-diag-matched-sensors-v1', card_sha256=card['card_sha256'], split=split,
                official=False, interpretation='descriptive_only', before='control', after='intervention',
                motion='observed' if observed else 'not_observed', contrasts=result)


def sensors(root):
    return sensor_report(*verified(root))


def render(report):
    from vla_diag_report import table, frac
    lines = ['# Matched sensor contrasts', '', f"Card: `{report['card_sha256']}`", '',
             'Control to intervention, one policy. Contrasts reuse starts; do not add their counts. '
             'The background mask is sized on its own trajectory, not on the divergent target-masked run.', '',
             'Rows describe the control; columns describe the intervention. **Never** means no strict window, '
             '**lost** means a strict window but not a strict endpoint, **terminal** means strict at the end. '
             'This does not imply continuous success.', '']

    def pair(label, p):
        return label, frac(p['before']), frac(p['after']), p['before_only'], p['after_only']

    for name, entry in report['contrasts'].items():
        lines += [f"## {name}: `{entry['control']}` to `{entry['intervention']}`", '']
        if entry['status'] != 'evaluated':
            lines += [entry['status'] + '.', '']
            continue
        r = entry['all']
        table(lines, ['Control / intervention', *STATES],
              [(a, *(r['state_table'][a][b] for b in STATES)) for a in STATES])
        cols = ['Event', 'Control', 'Intervention', 'Control only', 'Intervention only']
        table(lines, cols, [pair(label, r[k]) for label, k in (
            ('Ever strict', 'ever_strict'), ('Lost after a strict window', 'loss_after_strict_all'),
            ('Terminal strict', 'strict'), ('Other contact (3+ consecutive steps)', 'other_run3'),
            ('Goal held with contact in the terminal window', 'terminal_goal_with_contact'),
            ('Terminal if both ever strict', 'retained_given_both_ever_strict'),
            ('Terminal if both passed strict20', 'retained_given_both_strict20'))])
        sources = entry['by_task'].values()
        common = sum(task['retained_given_both_strict20']['n'] > 0 for task in sources)
        lines += [f'Source tasks with at least one joint strict20 pass: {common}/{len(sources)}.', '']
        for side in ('control', 'intervention'):
            f = r['followup_' + side]
            lines += [f"{side.title()}: strict20 / followed {frac(f['strict20_given_followed'])}; "
                      f"later lost / strict20 {frac(f['lost_given_strict20'])}.", '']
        if r['motion'] is not None:
            targets, episodes = r['motion']['requested_targets'], r['motion']['episodes']
            table(lines, cols, [pair('Targets transported', targets['transport']),
                                pair('Targets transported then clear', targets['transport_and_clear3']),
                                pair('Path if both transported', targets['clear3_path_given_both_transport']),
                                pair('Episodes with all paths', episodes['all_targets_with_path']),
                                pair('All paths and terminal strict', episodes['all_paths_and_terminal'])])
        else:
            lines += ['Motion not observed.', '']
    lines += ['Follow-up subsets are selected by outcomes. No opportunities means no rate. '
              'A path requires same-attempt transport and three clear steps on that target, '
              'not intentional release. No causal attribution or ranking.', '']
    return '\n'.join(lines)
