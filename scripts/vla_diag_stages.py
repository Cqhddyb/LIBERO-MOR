"""Read-only, ordered observations from verified Core v1 ledgers (not new policy scores)."""
from __future__ import annotations

from collections import Counter, defaultdict


def need(ok, message):
    if not ok:
        raise ValueError(message)


def fraction(k, n):
    need(0 <= k <= n, 'Non-nested observations')
    return dict(k=k, n=n, rate=round(k / n, 6) if n else None)


def flag(record, key):
    need(type(record.get(key)) is bool, f'Missing or invalid {key}')
    return record[key]


def when(record, key, horizon):
    need(key in record, f'Missing {key}; null (never) and missing (unknown) differ')
    value = record[key]
    need(value is None or type(value) is int and 1 <= value <= horizon, f'Invalid {key}')
    return value


def observe(row):
    """First occurrences only. Never infer an uninterrupted grasp or physical transport."""
    s, e = row['score'], row['probe_events']
    h = s['horizon']
    touch, grasp, goal, streak = (when(s, k + '_first', h) for k in ('touch', 'grasp', 'goal', 'strict'))
    first = when(e, 'first_grasp_step', h)
    label, obj = e['first_grasp_label'], e['first_grasp_instance']
    need(label in ('A', 'B', 'target', 'other', 'none'), 'First grasp class')
    need((first is None) == (obj is None) == (label == 'none'), 'First grasp identity')
    if first is not None:
        need(first >= 3 and isinstance(obj, str) and obj, 'First grasp onset')
    # The monitor stores just stable[0] on simultaneous grasps. Do not promote it to a choice.
    choice = 'none' if first is None else 'other_or_multiple'
    if first is not None and label != 'other' and obj in row['primary_targets']:
        choice = 'requested_set'
    contacts = s['terminal_contact_steps']
    need(isinstance(contacts, dict) and all(type(n) is int and 1 <= n <= 10 for n in contacts.values()),
         'Terminal contact counts')
    result = ordered(h, len(row['primary_targets']), touch, grasp, goal, streak, first, choice,
                     flag(s, 'strict'), flag(s, 'goal_maintained'), bool(contacts), s['strict20'])
    need(flag(s, 'followed') == result['followed'], 'Follow-up availability')
    need(s['endpoint_strict_loss'] is (result['lost'] if streak is not None else None), 'Endpoint loss')
    return result


def ordered(h, n_targets, touch, grasp, goal, streak, first, choice, strict, maintained, contact, strict20):
    """Shared sufficient statistics for self-checks and the public archived event projection."""
    for t in (touch, grasp, goal, streak, first):
        need(t is None or (type(t) is int and 1 <= t <= h), 'Out-of-range step')
    need(choice in ('none', 'requested_set', 'other_or_multiple') and (choice == 'none') == (first is None),
         'Missing first-grasp identity')
    need(first is None or first >= 3, 'First grasp onset')
    if grasp is not None:
        need(touch is not None and touch + 2 <= grasp, 'Bilateral streak without touch')
    if n_targets == 1:
        need(grasp is None or (first is not None and first <= grasp), 'Missing monitored first grasp')
        need(choice != 'requested_set' or first == grasp, 'Inconsistent target grasp')
    need(all(type(b) is bool for b in (strict, maintained, contact)), 'Terminal fields')
    need(strict == (maintained and not contact), 'Strict terminal window')
    need(not maintained or (goal is not None and goal <= h-9), 'Goal window without first goal')
    need(streak is None or (goal is not None and goal+9 <= streak), 'Impossible first strict window')
    need(not strict or streak is not None, 'Missing strict window')
    followed = streak is not None and streak+20 <= h
    need(type(strict20) is bool if followed else strict20 is None, 'Follow-up outcome')
    lost = streak is not None and not strict
    after = goal is not None and grasp is not None and goal > grasp
    phase = ('strict' if strict else 'strict_then_lost' if lost else
             'goal_no_strict_streak' if goal is not None else 'grasp_no_goal' if grasp is not None else
             'touch_no_grasp' if touch is not None else 'no_target_touch')
    return dict(choice=choice, phase=phase, strict=strict, touched=touch is not None,
                bilateral=grasp is not None, goal=goal is not None, after=after,
                goal_no_grasp=goal is not None and grasp is None,
                goal_before=goal is not None and grasp is not None and goal < grasp,
                goal_tie=goal is not None and goal == grasp,
                strict_ordered=after and strict, strict_outside=strict and not after,
                endpoint_contact=maintained and contact, lost=lost,
                strict20=strict20 is True, followed=followed,
                strict20_then_lost=strict20 is True and lost)


def stages(events):
    total = len(events)
    counts = Counter(k for e in events for k, value in e.items() if value is True)
    cross = Counter((e['choice'], e['phase']) for e in events)
    return dict(
        n=total, strict=fraction(counts['strict'], total),
        first_by_outcome={k: {phase: n for (label, phase), n in cross.items() if label == k}
                          for k in ('requested_set', 'other_or_multiple', 'none')},
        ordered_firsts=dict(
            touched=fraction(counts['touched'], total),
            bilateral3_given_touch=fraction(counts['bilateral'], counts['touched']),
            first_goal_after_bilateral3=fraction(counts['after'], counts['bilateral']),
            terminal_strict_given_order=fraction(counts['strict_ordered'], counts['after']),
        ),
        goal_ever=counts['goal'], goal_without_bilateral3=counts['goal_no_grasp'],
        goal_before_bilateral3=counts['goal_before'], goal_same_step_as_bilateral3=counts['goal_tie'],
        strict_outside_order=counts['strict_outside'], goal_maintained_with_terminal_contact=counts['endpoint_contact'],
        strict_streak_then_terminal_loss=counts['lost'],
        strict20_given_followed=fraction(counts['strict20'], counts['followed']),
        strict20_then_terminal_loss=counts['strict20_then_lost'],
    )


def slip(rows):
    # C3b is triggered on the first specified target, even for a two-object task.
    c = Counter()
    for r in rows:
        events = r['probe_events']
        trigger, confirmed, regrasp, relift = (flag(events, 'c3b_' + k) for k in (
            'triggered', 'confirmed_drop', 'regrasp_after_drop', 'relift_after_drop'))
        t = when(events, 'c3b_trigger_step', r['score']['horizon'])
        need(trigger == (t is not None) and trigger >= confirmed >= regrasp >= relift, 'C3b chain')
        ok = r['score']['strict']
        c.update(trigger=trigger, confirmed=confirmed, regrasp=regrasp, relift=relift,
                 strict=ok, confirmed_strict=ok and confirmed, relift_strict=ok and relift,
                 strict_without_relift=ok and confirmed and not relift)
    return dict(n=len(rows), not_triggered=len(rows)-c['trigger'], triggered_unconfirmed=c['trigger']-c['confirmed'],
                confirmed_given_trigger=fraction(c['confirmed'], c['trigger']),
                regrasp_given_confirmed=fraction(c['regrasp'], c['confirmed']),
                relift_given_regrasp=fraction(c['relift'], c['regrasp']),
                strict_given_relift=fraction(c['relift_strict'], c['relift']),
                strict_given_confirmed=fraction(c['confirmed_strict'], c['confirmed']),
                confirmed_strict_without_relift=c['strict_without_relift'], strict_all=fraction(c['strict'], len(rows)))


def interrupted(rows):
    c = Counter()
    for r in rows:
        events, h = r['probe_events'], r['score']['horizon']
        reached, undo, loop, either = (flag(events, 'c5b_' + k) for k in (
            'sg1_reached', 'sg1_undo', 'recontact_loopback', 'loopback_or_undo'))
        t = when(events, 'c5b_trigger_step', h)
        need(reached == (t is not None) and either == (undo or loop), 'C5b trigger or outcome')
        # First observed step after the 20-step interruption is trigger + 21 (1-based).
        visible = reached and t + 20 < h
        need(not either or visible, 'C5b event without observation opportunity')
        ok = r['score']['strict']
        c.update(reached=reached, visible=visible, undo=undo, loop=loop, either=either,
                 strict=ok, after_strict=visible and ok, recovered=either and ok)
    return dict(n=len(rows), not_reached=len(rows)-c['reached'], reached_too_late=c['reached']-c['visible'],
                observed_after_interrupt=c['visible'], undo=c['undo'], loopback=c['loop'],
                either_given_visible=fraction(c['either'], c['visible']),
                strict_given_either=fraction(c['recovered'], c['either']),
                strict_given_visible=fraction(c['after_strict'], c['visible']), strict_all=fraction(c['strict'], len(rows)))


def stage_report(rows, card):
    by_probe, suites, cardinality = defaultdict(list), defaultdict(list), defaultdict(list)
    originals = defaultdict(list)
    for r in rows:
        event = observe(r)
        by_probe[r['probe']].append(event)
        originals[r['probe']].append(r)
        suites[r['suite']].append(event)
        cardinality['single' if len(r['primary_targets']) == 1 else 'multiple'].append(event)
    need(by_probe.keys() <= card['probes'].keys(), 'Unknown probe')
    probes = {}
    for name, source in card['probes'].items():
        subset = by_probe[name]
        need(len(subset) == source['n_episodes'], 'Probe coverage drift')
        status = source['status']
        need((status == 'evaluated') if subset else (status in ('NC', 'untested')), 'Probe status')
        probes[name] = dict(status=status)
        if subset:
            probes[name].update(stages(subset))
            need(probes[name]['strict']['k'] == source['k_strict'], 'Endpoint mismatch')
            if name == 'C3b_grasp_slip':
                probes[name]['recovery'] = slip(originals[name])
            if name == 'C5b_subgoal_interrupt':
                probes[name]['interruption'] = interrupted(originals[name])
    return dict(schema='vla-diag-ordered-events-v1', official=False,
                card_sha256=card['card_sha256'], split=card['provenance']['split'], n=len(rows),
                unavailable=['general_lift_time', 'continuous_carry', 'release_time'],
                cause='not_identified_by_behavior', by_probe=probes,
                by_suite={k: stages(v) for k, v in suites.items()},
                by_target_count={k: stages(v) for k, v in cardinality.items()})
