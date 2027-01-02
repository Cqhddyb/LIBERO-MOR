"""Read-only Core v1: change the request, not the initial physical state.

A and B are distinct instructions AND goals. Passing both is not evidence that
an unused goal failed. Only B was additionally scored against A's predicates.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vla_diag_core_overlap as overlap
from vla_diag_compare import verified
from vla_diag_stages import need, observe

SCHEMA = 'vla-diag-core-request-transfer-v1'
CHANGE = 'C2_rebind'
SIZES = {'referent': 25, 'object': 25, 'destination': 15, 'object_and_destination': 5,
         'mug_then_close': 5, 'two_mug_assignment': 5}
SELECT = ('referent', 'object')
STAGES = ('no_target_touch', 'touch_no_grasp', 'grasp_no_goal', 'goal_no_strict_streak', 'strict_then_lost')
CHOICES = ('requested_set', 'other_or_multiple', 'none')


def kind(x, y):
    if x['suite'] in ('libero_spatial', 'libero_object'):
        need(len(x['primary_targets']) == len(y['primary_targets']) == 1 and
             x['primary_targets'] != y['primary_targets'] and x['allowed_receivers'] == y['allowed_receivers'],
             'not a single object switch')
        return 'referent' if x['suite'] == 'libero_spatial' else 'object'
    if x['suite'] == 'libero_goal':
        return 'destination' if x['primary_targets'] == y['primary_targets'] else 'object_and_destination'
    need(x['suite'] == 'libero_10', 'unexpected suite')
    return {2: 'mug_then_close', 7: 'two_mug_assignment'}[x['suite_task_index']]


def schedule(episodes):
    """Only called on the hash-checked manifest. Pairing precedes any outcome lookup."""
    overlap.index(episodes)
    clean = {e['pair_group_id']: e for e in episodes if e['probe'] == 's0'}
    pairs = {}
    for y in episodes:
        if y['probe'] != CHANGE:
            continue
        key = y['pair_group_id']
        x = clean[key]
        need(key not in pairs and x['instruction'] != y['instruction'] and
             x['goal_predicates'] == y['shortcut_goal_predicates'] != y['goal_predicates'] and
             all(x[k] == y[k] for k in ('task_uid', 'suite', 'suite_task_index', 'init_index', 'seed', 'max_steps')),
             'different pair or unchanged request')
        pairs[key] = (x, y, kind(x, y))
    need(Counter(s for _, _, s in pairs.values()) == SIZES, 'request strata changed')
    return dict(sorted(pairs.items()))


@dataclass(frozen=True)
class Pair:
    a: dict
    b: dict
    old_on_b: bool
    same_actions: bool | None
    same_end: bool | None


def attach(event, extra, horizon):
    relaxed, other, calls, us = extra
    need(type(relaxed) is type(other) is bool and (not event['strict'] or relaxed) and
         (not relaxed or event['strict'] or event['endpoint_contact']), 'incompatible terminal score')
    need((calls is None and us is None) or
         (type(calls) is type(us) is int and 0 < calls <= horizon and us >= 0), 'invalid inference record')
    return dict(event, relaxed=relaxed, other_run3=other, replans=calls, infer_us=us)


def pair(a, b, same_start, actions, end, old):
    need(same_start is True and type(old) is bool, 'handover or old-goal evidence missing')
    need(all(v is None or type(v) is bool for v in (actions, end)), 'digest comparison must be boolean')
    need(actions is not True or (end is True and a['strict'] == old), 'identical actions, inconsistent outcome')
    need(not old or not b['endpoint_contact'], 'strict old goal cannot have terminal contact')
    return Pair(a, b, old, actions, end)


def timing(row):
    if 'replan_latencies_ms' not in row:
        return [None, None]
    ms = row['replan_latencies_ms']
    need(type(ms) is list and ms, 'empty inference log')
    total = 0
    for value in ms:
        need(type(value) in (float, int), 'non-numeric latency')
        t = Decimal(str(value)) * 1000  # Core stores each call rounded to .001 ms
        need(t.is_finite() and t >= 0 and t == int(t), 'invalid latency')
        total += int(t)
    return [len(ms), total]


def from_rows(x, y, left, right, *, projected=False):
    def event(ep, row):
        need(all(row[k] == ep[k] for k in ('episode_id', 'task_uid', 'seed', 'probe', 'suite', 'pair_group_id',
                                            'init_index', 'primary_targets', 'instruction')) and
             row['score']['horizon'] == ep['max_steps'], 'episode mismatch')
        s = row['score']
        allowed = set(ep['allowed_receivers']) - set(ep['primary_targets'])
        relaxed = s['goal_maintained'] and set(s['terminal_contact_steps']) <= allowed
        need(s['relaxed'] is relaxed, 'wrong receiver contact')
        return attach(observe(row), [relaxed, s['other_run3'], *timing(row)], ep['max_steps'])

    def same(key):
        if key not in left and key not in right:
            return None
        need(all(isinstance(r.get(key), str) and re.fullmatch('[a-f0-9]{64}', r[key]) for r in (left, right)),
             'missing or invalid ' + key)
        return left[key] == right[key]

    a, b = event(x, left), event(y, right)
    sc = right['score']
    old = sc['shortcut_strict']
    if not projected:
        need(type(sc.get('shortcut_goal_maintained')) is bool and
             old is (sc['shortcut_goal_maintained'] and not sc['terminal_contact_steps']), 'wrong old-goal flag')
    return pair(a, b, same('handover_state_sha256'), same('executed_actions_sha256'),
                same('terminal_state_sha256'), old)


def interval(strata):
    """Exact empirical 2.5% / 97.5% quantiles in counts. Each task supplies all five slots."""
    dist = Counter({0: 1})
    for values in strata:
        counts = Counter(values)
        need(bool(counts), 'empty family')
        for _ in values:
            out = Counter()
            for a, m in dist.items():
                for b, n in counts.items():
                    out[a + b] += m * n
            dist = out
    result, seen, total = [], 0, sum(dist.values())
    for x, n in sorted(dist.items()):
        seen += n
        for q in (1, 39):
            if (seen - n) * 40 < q * total <= seen * 40:
                result.append(x)
    return result


def coverage(plan, labels, pairs):
    tasks = defaultdict(list)
    families = defaultdict(set)
    for g, (x, _, _) in plan.items():
        task = x['task_uid']
        families[x['suite']].add(task)
        tasks[task].append(g)
    need(sorted(map(len, families.values())) == [2, 4, 5, 5] and len(tasks) == 16 and
         all(len(slots) == 5 for slots in tasks.values()), 'incomplete family')
    by_task = {}
    for task, slots in tasks.items():
        a = sum(labels[g] for g in slots)
        b = both = None
        if pairs is not None:
            b = sum(pairs[g].b['strict'] for g in slots)
            both = sum(labels[g] and pairs[g].b['strict'] for g in slots)
        by_task[task] = dict(original=a, changed=b, both=both, delta=None if b is None else b-a)
    ci = {name: interval([[by_task[t][name] for t in group] for group in families.values()])
          if pairs is not None or name == 'original' else None for name in ('original', 'changed', 'both', 'delta')}
    breadth = disjoint = None
    if pairs is not None:
        breadth = [sum(v['both'] >= i for v in by_task.values()) for i in range(1, 6)]
        disjoint = sorted(t for t,v in by_task.items() if v['original'] and v['changed'] and not v['both'])
        need(sum(breadth) == sum(v['both'] for v in by_task.values()), 'coverage identity')
    return dict(by_task=by_task, both_at_least_1_to_5=breadth, disjoint_tasks=disjoint, ci95_counts=ci)


def cells(ab):
    c = Counter(ab)
    return dict(both=c[True, True], a_only=c[True, False], b_only=c[False, True], neither=c[False, False])


def side(events):
    counts = {key: sum(e[key] for e in events) for key in
              ('strict', 'lost', 'followed', 'strict20', 'strict20_then_lost', 'endpoint_contact', 'relaxed', 'other_run3')}
    for key in ('strict', 'relaxed'):
        counts[key + '_and_other'] = sum(e[key] and e['other_run3'] for e in events)
    for key in ('replans', 'infer_us'):
        counts[key] = None if events[0][key] is None else sum(e[key] for e in events)
    return counts


def summarize(rows):
    failed = [r for r in rows if r.a['strict'] and not r.b['strict']]
    phases = Counter(r.b['phase'] for r in failed)
    need(set(phases) <= set(STAGES), 'foreign failure phase')
    def optional(key):
        return None if getattr(rows[0], key) is None else sum(getattr(r, key) for r in rows)
    return dict(n=len(rows), original=side([r.a for r in rows]), changed=side([r.b for r in rows]),
                strict=cells((r.a['strict'], r.b['strict']) for r in rows),
                ever=cells((r.a['strict'] or r.a['lost'], r.b['strict'] or r.b['lost']) for r in rows),
                goals_on_b=cells((r.old_on_b, r.b['strict']) for r in rows),
                both_relaxed=sum(r.a['relaxed'] and r.b['relaxed'] for r in rows),
                both_strict_no_run3=sum(all(e['strict'] and not e['other_run3'] for e in (r.a, r.b)) for r in rows),
                a_only_b_phase={k: phases[k] for k in STAGES},
                a_only_flags=dict(old_on_b=sum(r.old_on_b for r in failed),
                                  endpoint_contact=sum(r.b['endpoint_contact'] for r in failed),
                                  strict20_then_lost=sum(r.b['strict20_then_lost'] for r in failed)),
                same_actions=optional('same_actions'), same_end=optional('same_end'))


def first_choice(rows):
    c = Counter((r.a['choice'], r.b['choice']) for r in rows)
    need(all(a in CHOICES and b in CHOICES for a, b in c), 'unknown grasp')
    return dict(n=len(rows), table={a: {b: c[a, b] for b in CHOICES} for a in CHOICES},
                both_strict=sum(r.a['strict'] and r.b['strict'] for r in rows),
                both_requested_and_strict=sum(all(e['strict'] and e['choice'] == 'requested_set' for e in (r.a, r.b))
                                              for r in rows))


def score(plan, card, labels, pairs):
    """Internal: validated rows or organizer-verified projections, never standalone participant labels."""
    c = card['probes'][CHANGE]
    nc = c['status'] == 'NC'
    need(set(plan) == set(labels) and all(type(x) is bool for x in labels.values()) and
         (pairs is None) == nc, 'missing baseline or NC mismatch')
    if not nc:
        need(set(plan) == set(pairs) and all(labels[g] is r.a['strict'] for g, r in pairs.items()), 'baseline mismatch')
    out = dict(schema=SCHEMA, card_sha256=card['card_sha256'], status=c['status'], n=len(plan),
               original_strict=sum(labels.values()), **coverage(plan, labels, pairs))
    if nc:
        return dict(out, overall=None, strata=None, single_switch=None)
    for fields in ([r.same_actions for r in pairs.values()], [r.same_end for r in pairs.values()],
                   [e['infer_us'] for r in pairs.values() for e in (r.a, r.b)]):
        need(len({v is None for v in fields}) == 1, 'partial metadata coverage')
    rows = list(pairs.values())
    overall = summarize(rows)
    y = overall['changed']
    old = overall['goals_on_b']
    need(c['status'] == 'evaluated' and (len(plan), y['strict'], y['relaxed'], y['other_run3'], old['both'] + old['a_only'])
         == tuple(c[k] for k in ('n_episodes', 'k_strict', 'k_relaxed', 'k_other_run3', 'k_default_shortcut_G_old')),
         'changed-request card mismatch')
    strata = {s: summarize([pairs[g] for g in plan if plan[g][2] == s]) for s in SIZES}
    switch = first_choice([pairs[g] for g in plan if plan[g][2] in SELECT])
    return dict(out, overall=overall, strata=strata, single_switch=switch)


def from_verified(card, rows, *, projected=False):
    # Recheck complete applicability, including probes not used by this view.
    overlap.from_verified(card, rows)
    by_id = {r['episode_id']: r for r in rows}
    plan = schedule(overlap.manifest())
    labels = {g: by_id[x['episode_id']]['score']['strict'] for g, (x, _, _) in plan.items()}
    pairs = None
    if card['probes'][CHANGE]['status'] != 'NC':
        pairs = {g: from_rows(x, y, by_id[x['episode_id']], by_id[y['episode_id']], projected=projected)
                 for g, (x, y, _) in plan.items()}
    return score(plan, card, labels, pairs)


def text(result):
    base = f"Original A: {result['original_strict']}/{result['n']} matched slots"
    r = result['overall']
    if r is None:
        return base + '; B and paired outcomes: NC (no language input)'
    joint = r['strict']['both']
    first = result['single_switch']
    flags = r['a_only_flags']
    goals = r['goals_on_b']
    lines = [base + f"; changed B: {r['changed']['strict']}/80; both: {joint}/80",
             f"Tasks with >=1..5 shared successes (of 16): {result['both_at_least_1_to_5']}",
             f"A-only: {r['strict']['a_only']}; B failures: {r['a_only_b_phase']}",
             f"Of these, B met old goal: {flags['old_on_b']}; held goal with contact: {flags['endpoint_contact']}",
             f"B executions vs both goals: {goals} (A=old goal, B=requested)",
             f"Single switches: first grasp matches both {first['table']['requested_set']['requested_set']}/50; "
             f"also strict on both {first['both_requested_and_strict']}/50",
             f"Both relaxed: {r['both_relaxed']}/80; both strict without other_run3: {r['both_strict_no_run3']}/80"]
    for k, s in result['strata'].items():
        lines.append(f"  {k}: A {s['original']['strict']}, B {s['changed']['strict']}, both {s['strict']['both']} / {s['n']}")
    if r['original']['infer_us'] is not None:
        lines.append('Worker-reported inference, not wall time (A/B): ' + ' / '.join(
            f"{r[k]['infer_us']/1e6:.3f}s in {r[k]['replans']} calls" for k in ('original', 'changed')))
    lines.append('Separate rollouts. Different goals, not a paraphrase or proof of exclusive following.')
    return '\n'.join(lines)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--out', required=True, type=Path, help='existing full Core self-check directory (read only)')
    cli.add_argument('--text', action='store_true')
    args = cli.parse_args()
    result = from_verified(*verified(args.out))
    print(text(result) if args.text else json.dumps(result, sort_keys=True, indent=2, allow_nan=False))
