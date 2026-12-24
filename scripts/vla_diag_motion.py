"""Self-check motion supplement. Never infer a release or lift from legacy firsts."""
from __future__ import annotations

from collections import Counter, defaultdict

from vla_diag_stages import fraction, need, observe, when


def target_summary(info, h):
    touch = when(info, 'touch', h)
    flags = Counter(touched=int(touch is not None))
    previous = None
    for a in info['attempts']:
        grasp, lift, transport, end, clear = (when(a, k, h) for k in
                                               ('grasp', 'lift', 'transport', 'break_step', 'clear3'))
        need(touch is not None and grasp is not None and grasp >= touch + 2, 'Unobserved grasp')
        if previous is not None:
            limit = previous['clear3'] or previous['break_step']
            need(grasp > previous['grasp'] and (previous['censored_by_shift'] or
                 limit is not None and grasp >= limit + 3), 'Overlapping attempts')
        need(end is None or grasp < end, 'Bilateral interval')
        need(lift is None or grasp <= lift < (end or h + 1), 'Lift outside grasp')
        need(transport is None or lift is not None and lift <= transport < (end or h + 1), 'Transport outside lift')
        need(clear is None or end is not None and end + 2 <= clear, 'Three clear frames required')
        need(type(a['forced_overlap']) is bool and type(a['censored_by_shift']) is bool, 'Intervention flags')
        need((clear is None and a['goal_at_clear3'] is None) or (clear is not None and
             type(a['goal_at_clear3']) is bool and not a['censored_by_shift']), 'Goal at disengagement')
        path = transport is not None and clear is not None
        flags.update(grasp=1, lift=lift is not None, transport=transport is not None,
                     disengaged=clear is not None, carried_clear=path,
                     goal_when_clear=path and a['goal_at_clear3'], forced_path=path and a['forced_overlap'],
                     unforced_path=path and not a['forced_overlap'], broken=end is not None,
                     interrupted=end is not None and clear is None and not a['censored_by_shift'],
                     carried_to_horizon=transport is not None and end is None and not a['censored_by_shift'],
                     short_followup=transport is not None and end is not None and h-end < 2,
                     shifted=a['censored_by_shift'], regrasp=previous is not None,
                     regrasp_after_clear=previous is not None and previous['clear3'] is not None)
        previous = a
    return {k for k, n in flags.items() if n}


def summarize(rows):
    episodes, targets = Counter(), Counter()
    cross = defaultdict(Counter)
    for row in rows:
        outcome = observe(row)
        data = row['motion']['targets']
        need(0 < len(data) == len(row['primary_targets']), 'Target count')
        flags = [target_summary(t, row['score']['horizon']) for t in data]
        for f in flags:
            targets.update(f)
        any_path = any('carried_clear' in f for f in flags)
        complete = all('carried_clear' in f for f in flags)
        phase = next((k for k in ('carried_clear', 'transport', 'lift', 'grasp', 'touched')
                      if any(k in f for f in flags)), 'untouched')
        strict = outcome['strict']
        cross[outcome['choice']][phase + ('_strict' if strict else '_non_strict')] += 1
        episodes.update(n=len(flags), strict=strict, any_path=any_path, complete=complete,
                        complete_strict=complete and strict, strict_no_path=strict and not any_path,
                        strict_outside_all=strict and not complete, endpoint_contact=outcome['endpoint_contact'],
                        lost=outcome['lost'], forced=row['probe_events'].get('c3b_triggered', False))
    # Counter.update(**kwargs) can retain bool values in a singleton group.
    episodes = Counter({k: int(v) for k, v in episodes.items()})
    n, t = len(rows), episodes['n']
    return dict(episodes=dict(n=n, strict=fraction(episodes['strict'], n),
                              first_choice_by_furthest_event_and_endpoint=dict(cross),
                              paths_any_target=episodes['any_path'], paths_all_targets=episodes['complete'],
                              strict_given_all_paths=fraction(episodes['complete_strict'], episodes['complete']),
                              strict_without_any_path=episodes['strict_no_path'],
                              strict_without_all_paths=episodes['strict_outside_all'],
                              terminal_goal_with_contact=episodes['endpoint_contact'],
                              strict_then_terminal_loss=episodes['lost'], slip_triggered=episodes['forced']),
                requested_targets=dict(n=t, touched=fraction(targets['touched'], t),
                    grasp_given_touch=fraction(targets['grasp'], targets['touched']),
                    lift_given_grasp=fraction(targets['lift'], targets['grasp']),
                    transport_given_lift=fraction(targets['transport'], targets['lift']),
                    clear3_given_transport=fraction(targets['carried_clear'], targets['transport']),
                    task_goal_at_clear3_given_path=fraction(targets['goal_when_clear'], targets['carried_clear']),
                    flags={k: targets[k] for k in ('disengaged', 'forced_path', 'unforced_path', 'broken',
                           'interrupted', 'carried_to_horizon', 'short_followup', 'shifted', 'regrasp',
                           'regrasp_after_clear')}))


def motion_report(rows, card):
    out = dict(schema='vla-diag-motion-report-v1', official=False, card_sha256=card['card_sha256'],
               split=card['provenance']['split'], n=len(rows), nc=card['provenance']['nc'])
    if not any('motion' in r for r in rows):
        return dict(out, status='not_observed', by_probe=None)
    need(all('motion' in r for r in rows), 'Partial motion ledger')
    by_probe = defaultdict(list)
    for row in rows:
        by_probe[row['probe']].append(row)
    return dict(out, status='observed', by_probe={p: summarize(rs) for p, rs in by_probe.items()},
                interpretation='descriptive_only', intentional_release='not_identified')
