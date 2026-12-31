"""Independent count from the raw-hash join, not the contact scorer or its filters."""
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import archive348 as a
from archive348 import read, pin, encode, require


def same(observed, expected):
    require(encode(observed) == encode(expected), 'contact recount mismatch')


def paired(x, y, n=820):
    return dict(both=len(x & y), left_only=len(x-y), right_only=len(y-x), neither=n-len(x|y))


def sufficient(v, ticks, mm, deg):
    return v[0] <= ticks and v[1] <= mm+1e-9 and v[2] <= deg+1e-9


def surface_front(ids, points):
    # Direct pairwise dominance (not the scorer's sorted traversal).
    candidates = {i:points[i] for i in ids if i in points}
    answer = []
    for v in sorted(set(candidates.values())):
        if any(u != v and all(x <= y for x, y in zip(u, v)) for u in candidates.values()):
            continue
        witnesses = sorted(i for i, u in candidates.items() if u == v)
        answer.append(dict(witness=witnesses[0], ties=len(witnesses), ticks=v[0], mm=v[1], deg=v[2]))
    return answer


def exposure(values, flags, run3):
    result = {}
    for label, outside in product(('zero', 'brief', 'long'), (False, True)):
        lo, hi = {'zero':(0,0), 'brief':(1,2), 'long':(3,280)}[label]
        sample = {i for i, (n, mm, deg) in values.items() if lo <= n <= hi and (max(mm, deg) > 10+1e-9) == outside}
        result[label+('_outside' if outside else '_within')] = dict(n=len(sample),
            strict=len(flags['strict'] & sample), tolerant=len(flags['tolerant'] & sample),
            any_bystander_run3=len(run3 & sample))
    return result


def recount(requests, events, source):
    flags = {k:set() for k in ('strict','relaxed','released','tolerant')}
    all_cost, feasible, run3 = {}, {}, set()
    roles = defaultdict(dict)
    examples = {}
    losses, gains = Counter(), Counter()
    no_fingers = more_ticks = just_ticks = just_motion = 0
    for e in events:
        rid = e['request']
        if rid not in requests:
            continue
        r = requests[rid]
        _, target, region = r['predicates'][0]
        receiver = region.removesuffix('_contain_region')
        proc = source.pop(e['raw'])
        t = proc['terminal']
        tail = set(t['terminal_contact_steps'])
        n = proc['collateral']['contact_ticks']
        by = proc['collateral']['by_body']
        mm, deg = (max(x[k] for x in by.values()) for k in ('max_mm','max_deg'))
        all_cost[rid] = n, mm, deg
        for name, b in by.items():
            if name == 'white_yellow_mug_1':
                role = 'spare_mug'
            elif name in ('plate_1','basket_1','wooden_tray_1'):
                role = 'other_receiver'
            else:
                role = 'other_target'
            require(rid not in roles[role], 'role alias')
            roles[role][rid] = b['contact_ticks'], b['max_mm'], b['max_deg']
        no_fingers += n != 0 and t['other_steps'] == 0
        more_ticks += n != t['other_steps']
        if t['other_run3']:
            run3.add(rid)
        if 1 <= n <= 2 or len({e['strict'], t['relaxed'], e['tolerant']}) > 1:
            receiver_contact = receiver in tail
            incidental = bool(tail & set(by))
            if incidental:
                kind = 'both' if receiver_contact else 'bystander'
            else:
                kind = 'receiver' if receiver_contact else 'none'
            examples[rid] = dict(strict=e['strict'], relaxed=t['relaxed'], tolerant=e['tolerant'],
                released=t['goal_maintained'] and target not in tail, end=kind, run3=t['other_run3'],
                cost=all_cost[rid], parts={k:items[rid] for k,items in roles.items()},
                terminal_finger_ticks=t['terminal_contact_steps'], finger_ticks=t['other_steps'])
        if not t['goal_maintained'] or target in tail:
            require(not e['strict'] and not e['tolerant'], 'false endpoint')
            continue
        feasible[rid] = all_cost[rid]
        flags['released'].add(rid)
        if not tail:
            flags['strict'].add(rid)
        if not (tail-{receiver}):
            flags['relaxed'].add(rid)
        if n <= 2 and all(b['within_limits'] for b in by.values()):
            flags['tolerant'].add(rid)
        same([e['strict'], e['tolerant']], [not tail, sufficient(feasible[rid], 2, 10, 10)])
        if e['strict'] and not e['tolerant']:
            losses['+'.join(k for k, x, lim in [('ticks',n,2),('mm',mm,10),('deg',deg,10)] if x > lim+1e-9)] += 1
        if e['tolerant'] and not e['strict']:
            k = 'receiver' if tail == {receiver} else 'both' if receiver in tail else 'bystander'
            gains[k+('_no_brush' if not n else '_brush')] += 1
        just_ticks += n <= 2 and not e['tolerant']
        just_motion += max(mm,deg) <= 10+1e-9 and not e['tolerant']
    require(set(all_cost) == set(requests) and all(set(v) == set(requests) for v in roles.values()), 'missing trials')
    faces = defaultdict(lambda: defaultdict(set))
    for i, r in requests.items():
        faces[tuple(r['predicates'][0])][r['arena']].add(i)
    goals = [dict(predicate=list(g), frontier=surface_front(set.union(*ws.values()), feasible),
                  surfaces={w:surface_front(ids, feasible) for w, ids in ws.items()}) for g, ws in sorted(faces.items())]
    result = dict(brief_or_discordant=examples,
                  strict_vs_tolerant=paired(flags['strict'],flags['tolerant']),
                  relaxed_vs_tolerant=paired(flags['relaxed'],flags['tolerant']),
                  extra_if_ticks_only=just_ticks, extra_if_pose_only=just_motion,
                  robot_without_fingers=no_fingers, robot_more_ticks_than_fingers=more_ticks,
                  strict_only=dict(losses), tolerant_only=dict(gains), exposures=exposure(all_cost,flags,run3),
                  by_role={r:exposure(v,flags,run3) for r,v in roles.items()}, by_goal=goals)
    return result, flags, feasible


def check(card):
    plan, log = a.inputs()
    raw = {pin(r):r['physical']['process'] for r in a.archive() if len(r['physical']['process']['stable_grips'])==1}
    require(len(raw) == 1664, 'wrong source roster')
    requests = {r['request_id']:r for r in plan['requests'] if len(r['predicates']) == 1}
    require(len(requests)==820 and len(plan['requests'])==1494, 'request count')
    groups, flags, eligible = {}, {}, {}
    for peer, rows in log['observations'].items():
        groups[peer], flags[peer], eligible[peer] = recount(requests, rows, raw)
    require(len(raw) == 24, 'unpaired count')

    def count(ids):
        pairs = {(tuple(requests[i]['predicates'][0]),requests[i]['arena']) for i in ids}
        return dict(requests=len(ids),goals=len({p for p, w in pairs}),cells=len(pairs))

    def compare(sets):
        return dict(coverage={p:count(v) for p,v in sets.items()},
                    paired=[dict(left='molmo',right='tbd',**paired(sets['molmo'],sets['tbd']))])

    endpoints = {name:compare({p:by_name[name] for p, by_name in flags.items()}) for name in flags['molmo']}
    sweep = []
    for n, m, d in product([0,1,2,5],[5,10,20],[5,10,20]):
        accepted = {p:{i for i,v in vs.items() if sufficient(v,n,m,d)} for p,vs in eligible.items()}
        sweep.append(dict(ticks=n, mm=m, deg=d, **compare(accepted)))
    same(card, dict(schema='atlas-contact-cost-v1', roster=a.PLAN, observations=a.EVENTS, peers=groups,
                    denominators=dict(**count(requests),starts=len({r['start_id'] for r in requests.values()}),
                                      excluded_joint=674), endpoints=endpoints,sweep=sweep))


if __name__ == '__main__':
    report = read(a.HERE/'contact.json')
    check(report)
    print('full independent recount, matched sweep and every witness OK', pin(report))
