"""Where did each carried attempt end? Read-only supplement to verified motion reports."""
from __future__ import annotations

from collections import Counter, defaultdict

from vla_diag_motion import motion_report
from vla_diag_stages import fraction, need

ENDS = ('clear3', 'shift_censored', 'regrasp_before_clear3', 'held_to_horizon',
        'short_followup', 'other_no_clear3')
TARGETS = ('same_attempt', 'later_different_attempt', 'earlier_only', 'never_clear3')
PATHS = ('no_transport', 'transport_no_path', 'some_targets', 'all_targets')
STATES = ('never_strict', 'lost', 'terminal')


def ending(a, has_next, horizon):
    if a['clear3'] is not None:
        return 'clear3'
    if a['censored_by_shift']:
        return 'shift_censored'
    if has_next:
        return 'regrasp_before_clear3'
    if a['break_step'] is None:
        return 'held_to_horizon'
    if horizon - a['break_step'] < 2:
        return 'short_followup'
    return 'other_no_clear3'


def classify(target, horizon):
    """After motion_report validated the event order, preserve the attempt boundaries."""
    seq = target['attempts']
    carries = [(i, a) for i, a in enumerate(seq) if a['transport'] is not None]
    if not carries:
        return [], None
    attempts = [(ending(a, i + 1 < len(seq), horizon), a['forced_overlap']) for i, a in carries]
    if any(reason == 'clear3' for reason, _ in attempts):
        return attempts, 'same_attempt'
    # With no complete path, even a clear event later in time belongs to a different grasp.
    clears = [i for i, a in enumerate(seq) if a['clear3'] is not None]
    if not clears:
        return attempts, 'never_clear3'
    return attempts, 'later_different_attempt' if clears[-1] > carries[0][0] else 'earlier_only'


def summarize(rows, original):
    attempts, targets, matrix = Counter(), Counter(), Counter()
    requested = later_path = 0
    for row in rows:
        score = row['score']
        objects = row['motion']['targets']
        requested += len(objects)
        carried = paths = 0
        for index, obj in enumerate(objects):
            for a in obj['attempts']:
                need(not a['censored_by_shift'] or (row['probe'] == 'C3a_displacement' and index == 0),
                     'Shift outside the displaced target')
                need(not a['forced_overlap'] or (row['probe'] == 'C3b_grasp_slip' and
                     row['probe_events'].get('c3b_triggered') is True), 'Unexpected forced opening')
            ends, kind = classify(obj, score['horizon'])
            if not ends:
                continue
            attempts.update(ends)
            targets[kind] += 1
            carried += 1
            paths += kind == 'same_attempt'
            later_path += kind == 'same_attempt' and ends[0][0] != 'clear3'
        path = ('no_transport' if not carried else 'transport_no_path' if not paths else
                'all_targets' if paths == len(objects) else 'some_targets')
        state = 'terminal' if score['strict'] else 'lost' if score['strict_first'] is not None else 'never_strict'
        matrix[path, state] += 1

    def partition(forced):
        bins = {key: sum(attempts[key, x] for x in (True, False) if forced is None or x == forced) for key in ENDS}
        n = sum(bins.values())
        return dict(n=n, endings=bins, clear3=fraction(bins['clear3'], n))

    all_attempts = partition(None)
    n = sum(targets.values())
    by_object = dict(requested=requested, transported=n, outcomes={k: targets[k] for k in TARGETS},
                     same_attempt=fraction(targets['same_attempt'], n),
                     path_only_on_later_carry=later_path)
    cross = {p: {s: matrix[p, s] for s in STATES} for p in PATHS}
    e, t = original['episodes'], original['requested_targets']
    need(all_attempts['n'] == sum(attempts.values()) and sum(by_object['outcomes'].values()) == n and
         requested == t['n'] and n == t['transport_given_lift']['k'] and
         by_object['same_attempt'] == t['clear3_given_transport'], 'Motion target count disagreement')
    need(sum(matrix.values()) == len(rows) == e['n'] and
         sum(cross['all_targets'].values()) == e['paths_all_targets'] and
         sum(cross['some_targets'].values()) + e['paths_all_targets'] == e['paths_any_target'] and
         cross['all_targets']['terminal'] == e['strict_given_all_paths']['k'] and
         sum(x['terminal'] for x in cross.values()) == e['strict']['k'] and
         sum(x['lost'] for x in cross.values()) == e['strict_then_terminal_loss'], 'Motion endpoint disagreement')
    return dict(carried_attempts=dict(all=all_attempts, forced_overlap=partition(True),
                                     no_forced_overlap=partition(False)),
                targets=by_object, episodes=dict(n=len(rows), path_by_endpoint=cross))


def attempt_report(card, rows):
    """Use only after verified() or a checked motion projection, not unverified rows."""
    original = motion_report(rows, card)
    report = dict(schema='vla-diag-attempts-v1', official=False, status=original['status'],
                  card_sha256=card['card_sha256'], split=original['split'], nc=original['nc'],
                  intentional_release='not_identified', n=len(rows), by_probe=None)
    if original['status'] == 'not_observed':
        return report
    groups = defaultdict(list)
    for row in rows:
        groups[row['probe']].append(row)
    need(groups.keys() <= card['probes'].keys() and len({r['episode_id'] for r in rows}) == len(rows),
         'Unknown probe or duplicate episode')
    report['by_probe'] = {}
    for name, spec in card['probes'].items():
        rs = groups[name]
        need(len(rs) == spec['n_episodes'] and (spec['status'] == 'evaluated' if rs else
             spec['status'] in ('NC', 'untested')), 'Attempt coverage mismatch')
        data = report['by_probe'][name] = dict(status=spec['status'])
        if rs:
            data.update(summarize(rs, original['by_probe'][name]))
    return report


def render(data):
    from vla_diag_report import frac, table
    lines = ['# After transport', '', f"Card: `{data['card_sha256']}`", '']
    if data['status'] == 'not_observed':
        return '\n'.join(lines + ['Motion not observed. No attempt counts are available.', ''])
    measured = {k: v for k, v in sorted(data['by_probe'].items()) if v['status'] == 'evaluated'}
    lines += ['One row per probe. A target may contribute several carries. A clear event means three '
              'frames without finger contact, not an intentional release.', '', '## Carried attempts', '']
    table(lines, ['Probe', 'Clear / carries', 'Shift censored', 'New grasp first', 'Held at end',
                  'Too little time', 'Other without clear'],
          [(p, frac(a['clear3']), *(a['endings'][k] for k in ENDS[1:])) for p, item in measured.items()
           for a in [item['carried_attempts']['all']]])
    lines += ['## Target occurrences', '', 'Later and earlier clears refer to other grasps of the same '
              'object with no complete path. A later successful carry is a subset of same-attempt paths.', '']
    table(lines, ['Probe', 'Same attempt / transported', 'Clear on later grasp', 'Clear earlier only',
                  'Never clear', 'First path on later carry'],
          [(p, frac(item['targets']['same_attempt']), *(item['targets']['outcomes'][k] for k in TARGETS[1:]),
            item['targets']['path_only_on_later_carry'])
           for p, item in measured.items()])
    lines += ['## Episodes', '', 'Each episode appears once. The strict endpoint remains the score.', '']
    table(lines, ['Probe', 'Path', 'Never strict', 'Strict then lost', 'Terminal strict'],
          [(p, path, *(cells[k] for k in STATES)) for p, item in measured.items() for path in PATHS
           for cells in [item['episodes']['path_by_endpoint'][path]] if any(cells.values())])
    for name, entry in sorted(data['by_probe'].items()):
        if entry['status'] != 'evaluated':
            lines.append(f"- `{name}`: {entry['status']}")
    return '\n'.join(lines).rstrip() + '\n'
