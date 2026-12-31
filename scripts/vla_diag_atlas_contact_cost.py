"""Audit bystander cost without silently changing strict success (clean Atlas singles).

Requires the evaluator's independently anchored event ledger and verified trials.
Only summaries of sampled poses and contacts are present. No causal inference.
"""
import argparse
from collections import Counter, defaultdict
from itertools import combinations, product
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vla_diag_atlas as atlas
import vla_diag_atlas_low as low
import vla_diag_atlas_repeat_paths as paths
from vla_diag_atlas_outcomes import bind, cells, encode, pin, read, require

ROLES = ('other_target', 'other_receiver', 'spare_mug')
DEFAULT = (2, 10, 10)
GRID = tuple(product((0, 1, 2, 5), (5, 10, 20), (5, 10, 20)))
EPS = 1e-9  # Match the original pose test, not display rounding.


def resolve(request):
    """Bind all five physical bodies; a BDDL region is not a contact body."""
    name = request['scene_id']
    scene = atlas.SCENES.get(name) or low.SCENES.get(name)
    require(scene is not None, 'unknown scene')
    starts = [i for i in range(len(atlas.LAYOUTS)) if scene.start(i)['start_id'] == request['start_id']]
    goals = [g for g in ('ap', 'ar', 'bp', 'br') if scene.detail(g)['predicates'] == request['predicates']]
    require(len(starts) == len(goals) == 1, 'unregistered start or predicate')
    goal = goals[0]
    meta, _ = scene.compile(starts[0], goal)
    require(all(request[k] == meta[k] for k in ('request_id', 'arena', 'seed', 'physical_sha256',
                'semantic_id', 'bddl_sha256')) and request['prompt'] == meta['instruction'], 'changed trial design')
    names = dict(zip('abprx', map(atlas.inst, scene.objects), strict=True))
    target, receiver = goal
    roles = {names['b' if target == 'a' else 'a']: ROLES[0],
             names['r' if receiver == 'p' else 'p']: ROLES[1], names['x']: ROLES[2]}
    return names[target], names[receiver], roles


def excess(cost, limit=DEFAULT):
    ticks, mm, deg = cost
    return ticks > limit[0], mm > limit[1]+EPS, deg > limit[2]+EPS


def record(proc, scope):
    """Extra role and cross-stream checks after paths.trace has bound the receipt."""
    target, receiver, roles = scope
    t, impact = proc['terminal'], proc['collateral']
    end, by = t['terminal_contact_steps'], impact['by_body']
    require(set(by) == set(roles) and set(end) <= {target, receiver, *roles}, 'wrong physical bodies')
    ticks, fingers = impact['contact_ticks'], t['other_steps']
    # With no run of three, each full triple contains at most two events.
    max_without_run = 280 - 280//3
    require(type(fingers) is int and 0 <= fingers <= ticks and t['other_total3'] is (fingers >= 3) and
            type(t['other_run3']) is bool and (fingers >= 3 if t['other_run3'] else fingers <= max_without_run),
            'invalid finger counts')
    parts = {}
    for name, b in by.items():
        require(end.get(name, 0) <= min(b['contact_ticks'], fingers) and b['max_deg'] <= 180,
                'impossible contact or tilt')
        parts[roles[name]] = (b['contact_ticks'], b['max_mm'], b['max_deg'])
    # Fingers outside the last ten samples have only 270 ticks available.
    require(fingers <= 270 + min(10, sum(end.get(name, 0) for name in roles)), 'terminal contact gap')
    cost = ticks, max(c[1] for c in parts.values()), max(c[2] for c in parts.values())
    held = t['goal_maintained']
    released = held and target not in end
    relaxed = held and set(end) <= {receiver}
    strict = held and not end
    tolerant = released and not any(excess(cost))
    require(t['relaxed'] is relaxed and t['relaxed_only'] is (relaxed and not strict) and
            t['terminal_disallowed'] == sorted(set(end)-{receiver}) and t['strict'] is strict and
            proc['quality']['tolerant'] is tolerant, 'conflicting terminal verdicts')
    other = not set(end).isdisjoint(roles)
    kind = ('none', 'receiver', 'bystander', 'both')[int(receiver in end) + 2*other]
    return dict(cost=cost, parts=parts, terminal_finger_ticks=end, released=released, strict=strict, relaxed=relaxed,
                tolerant=tolerant, end=kind, run3=t['other_run3'], finger_ticks=fingers)


def groups(trials, role=None):
    """Rows are episodes for every role. Never attribute episode finger flags to a body."""
    table = {}
    for bucket, moved in product(('zero', 'brief', 'long'), (False, True)):
        label = bucket + ('_outside' if moved else '_within')
        table[label] = dict(n=0, strict=0, tolerant=0, any_bystander_run3=0)
    for row in trials:
        cost = row['parts'][role] if role else row['cost']
        n = cost[0]
        bucket = 'zero' if not n else 'brief' if n <= 2 else 'long'
        label = bucket + ('_outside' if any(excess(cost)[1:]) else '_within')
        block = table[label]
        block['n'] += 1
        block['strict'] += row['strict']
        block['tolerant'] += row['tolerant']
        block['any_bystander_run3'] += row['run3']
    return table


def frontier(rows, ids):
    """Return attainable weakly Pareto-minimal budgets and a deterministic witness."""
    points = defaultdict(list)
    for rid in ids:
        if rows[rid]['released']:
            points[rows[rid]['cost']].append(rid)
    keep = []
    for (n, mm, deg), rids in sorted(points.items()):
        # Earlier points have <= ticks. Exact costs, not the threshold test's epsilon.
        if not any(p['mm'] <= mm and p['deg'] <= deg for p in keep):
            keep.append(dict(ticks=n, mm=mm, deg=deg, witness=min(rids), ties=len(rids)))
    return keep


def coverage(roster, hits):
    return dict(requests=len(hits), goals=len({roster[k]['semantic_id'] for k in hits}),
                cells=len({(roster[k]['semantic_id'], roster[k]['arena']) for k in hits}))


def panel(roster, hits):
    paired = [dict(left=a, right=b, **cells((i in hits[a], i in hits[b]) for i in roster))
              for a, b in combinations(sorted(hits), 2)]
    return dict(coverage={p:coverage(roster, ids) for p, ids in hits.items()}, paired=paired)


def describe(rows, goals):
    trials = list(rows.values())
    losses, gains = Counter(), Counter()
    for row in trials:
        if row['strict'] and not row['tolerant']:
            losses['+'.join(name for name, flag in zip(('ticks', 'mm', 'deg'), excess(row['cost'])) if flag)] += 1
        if row['tolerant'] and not row['strict']:
            gains[row['end'] + ('_brush' if row['cost'][0] else '_no_brush')] += 1
    front = []
    for pred, ws in sorted(goals.items()):
        ids = [rid for group in ws.values() for rid in group]
        front.append(dict(predicate=list(pred), frontier=frontier(rows, ids),
                          surfaces={w:frontier(rows, group) for w, group in ws.items()}))
    # Publish the actual costs, not just a narrative example. These subsets can overlap.
    examples = {i:r for i, r in rows.items() if 1 <= r['cost'][0] <= 2 or
                r['strict'] != r['tolerant'] or r['relaxed'] != r['tolerant']}
    return dict(brief_or_discordant=examples,
                strict_vs_tolerant=cells((r['strict'], r['tolerant']) for r in trials),
                relaxed_vs_tolerant=cells((r['relaxed'], r['tolerant']) for r in trials),
                strict_only=dict(losses), tolerant_only=dict(gains),
                extra_if_ticks_only=sum(r['released'] and r['cost'][0] <= 2 and not r['tolerant'] for r in trials),
                extra_if_pose_only=sum(r['released'] and not any(excess(r['cost'])[1:]) and not r['tolerant']
                                       for r in trials),
                robot_without_fingers=sum(r['cost'][0] > 0 and not r['finger_ticks'] for r in trials),
                robot_more_ticks_than_fingers=sum(r['cost'][0] > r['finger_ticks'] for r in trials),
                exposures=groups(trials), by_role={role:groups(trials, role) for role in ROLES}, by_goal=front)


def score(plan, plan_pin, events, events_pin, trials):
    require(pin(events) == events_pin, 'changed event log')
    all_requests, data = bind(plan, plan_pin, events)
    roster = {i:r for i, r in all_requests.items() if len(r['predicates']) == 1}
    require(roster, 'no single placements')
    scopes = {i:resolve(r) for i, r in roster.items()}
    pending = {rs[i]['key']:(p, i) for p, rs in data.items() for i in roster}
    peers = {p:{} for p in data}
    for raw in trials:
        require(raw['key'] in pending, 'unexpected or repeated trial')
        p, i = pending.pop(raw['key'])
        paths.trace(roster[i], data[p][i], raw)
        peers[p][i] = record(raw['physical']['process'], scopes[i])
    require(not pending, 'incomplete trial ledger')
    goals = defaultdict(lambda: defaultdict(list))
    for i, r in roster.items():
        goals[tuple(r['predicates'][0])][r['arena']].append(i)
    endpoints = {}
    for name in ('strict', 'relaxed', 'tolerant', 'released'):
        hits = {p:{i for i, row in rows.items() if row[name]} for p, rows in peers.items()}
        endpoints[name] = panel(roster, hits)
    sweep = []
    for cap in GRID:
        hits = {p:{i for i, row in rows.items() if row['released'] and not any(excess(row['cost'], cap))}
                for p, rows in peers.items()}
        result = panel(roster, hits)
        require(cap != DEFAULT or result == endpoints['tolerant'], 'changed low-impact anchor')
        sweep.append(dict(ticks=cap[0], mm=cap[1], deg=cap[2], **result))
    n = dict(**coverage(roster, roster), starts=len({r['start_id'] for r in roster.values()}),
             excluded_joint=len(all_requests)-len(roster))
    return dict(schema='atlas-contact-cost-v1', roster=plan_pin, observations=events_pin, denominators=n,
                endpoints=endpoints, sweep=sweep, peers={p:describe(rows, goals) for p, rows in peers.items()})


def display(card):
    print('per peer:', card['denominators'])
    for name, value in card['endpoints'].items():
        print(name, value)
    for peer, result in card['peers'].items():
        for field in ('strict_only', 'tolerant_only', 'extra_if_ticks_only', 'extra_if_pose_only', 'exposures'):
            print(peer, field, result[field])
    print('card', pin(card))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('plan', 'events', 'trials'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--plan-pin', required=True)
    parser.add_argument('--events-pin', required=True)
    parser.add_argument('--check', type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    card = score(read(args.plan), args.plan_pin, read(args.events), args.events_pin, read(args.trials))
    if args.check:
        require(encode(card) == encode(read(args.check)), 'changed contact card')
    if args.out:
        with args.out.open('xb') as f:
            f.write(encode(card)+b'\n')
    display(card)
