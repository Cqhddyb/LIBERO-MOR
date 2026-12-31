"""Second arithmetic reader. Use receipt hashes, literal predicates and raw segment counts."""
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import archive348 as a
from archive348 import read, encode, require, pin


def same(x, y, message):
    require(encode(x) == encode(y), message)


def waiting(events, key):
    if not events or events[0][key] is None:
        require(all(e[key] is None for e in events), 'mixed prefix availability')
        return None
    ticks = sum(e[key]['ticks'] for e in events)
    wall = sum(e[key]['wall_ns'] for e in events)
    return dict(episodes=len(events), ticks=ticks, calls=sum(e[key]['calls'] for e in events),
                wall_ns=wall, blocked_ns=sum(e[key]['blocked_ns'] for e in events),
                sim_ns=ticks*50000000, wall_minus_sim_ns=wall-ticks*50000000)


def fail(n, y, k):
    miss = Fraction(1)
    for i in range(k):
        miss *= Fraction(max(0,n-y-i), n-i)
    return miss


def expected(by_goal, k):
    values = {}
    for m in ('strict','strict_no_early_repeat','strict_no_repeat_anytime','first_pass','tolerant'):
        any_count = each_count = Fraction()
        for faces in by_goal.values():
            none = every = Fraction(1)
            for events in faces.values():
                q = fail(len(events), sum(m in flags for flags, _ in events), k)
                none *= q
                every *= 1-q
            any_count += 1-none
            if len(faces) > 1:
                each_count += every
        values[m] = {'any_goal':str(any_count), 'every_surface':str(each_count)}
    values['strict_repeat_gap'] = {
        key:str(Fraction(x) - Fraction(values['strict_no_early_repeat'][key]))
        for key,x in values['strict'].items()}
    return dict(k=k, expected=values)


def audit(peer, rows, requests, records):
    paths = ('neither', 'grip_only', 'close_only', 'both')
    by_goal = defaultdict(lambda:defaultdict(list))
    bins = defaultdict(list)
    for e in rows:
        req = requests[e['request']]
        if len(req['predicates']) != 1:
            continue
        process = records.pop(e['raw'])
        c = process['close_segments']
        g, = process['stable_grips'].values()
        terminal = process['terminal']
        t = terminal['strict_first']
        def label(u):
            return paths[2*(len([v for v in c if v<=u])>=2) + (len([v for v in g if v<=u])>=2)]
        before = None if t is None else label(t)
        after = label(280)
        names = set()
        if terminal['strict']:
            names.add('strict')
            if before == 'neither':
                names.add('strict_no_early_repeat')
            if after == 'neither':
                names.add('strict_no_repeat_anytime')
        q = process['quality']
        if q['tolerant']:
            names.add('tolerant')
        if q['first_pass']:
            names.add('first_pass')
        if q['with_light_contact']:
            names.add('light_contact')
        if e['strict'] != e['tolerant']:
            names.add('strict_only' if e['strict'] else 'tolerant_only')
        key = 'never' if t is None else 'strict' if terminal['strict'] else 'lost'
        bins[key, before, after].append(e)
        by_goal[tuple(req['predicates'][0])][req['arena']].append((names, before))
    require(len(peer['strata']) == len(bins), 'wrong stratum count')
    for kind, repeated in (('early_repeat',True), ('no_early_repeat',False)):
        events = [e for (status,early,late),items in bins.items() if status=='strict' and
                  (early!='neither')==repeated for e in items]
        same(peer['strict_clocks'][kind],dict(n=len(events),through_confirmation=waiting(events,'first'),
                                             total=waiting(events,'full')), 'conditional costs')
    for entry in peer['strata']:
        events = bins.pop((entry['outcome'], entry['at_confirmation'], entry['at_end']))
        follow = [e['strict20'] for e in events if e['strict20'] is not None]
        same(entry['held20'], dict(yes=sum(follow), n=len(follow), rate=sum(follow)/len(follow) if follow else None),
             'hold counts')
        same(entry['prefix'], waiting(events, 'first'), 'prefix costs')
        same(entry['total'], waiting(events, 'full'), 'whole costs')
        same(entry['requests'], len(events), 'wrong cell size')
    require(not bins, 'stratum missing')
    kmax = min(len(v) for group in by_goal.values() for v in group.values())
    same(peer['balanced'], [expected(by_goal,k) for k in range(1,kmax+1)], 'unequal opportunities')
    groups = {}
    for fields in peer['by_goal']:
        key = tuple(fields['predicate'])
        require(key not in groups, 'duplicate meaning')
        groups[key] = by_goal[key]
        observed = set()
        for w, cell in fields['surfaces'].items():
            trials = groups[key][w]
            raw_paths = Counter(p for flags,p in trials if 'strict' in flags)
            observed.update(raw_paths)
            same(cell['paths'], {p:raw_paths[p] for p in paths}, 'wrong path counts')
            same(cell['n'],len(trials),'wrong surface denominator')
            for name in peer['coverage']:
                same(cell[name],sum(name in flags for flags,p in trials),'wrong event by goal and surface')
        require(observed == set(fields['strict_paths']) and fields['surfaces'].keys() == groups[key].keys(),
                'wrong alternatives or missing workspace')
    require(groups.keys() == by_goal.keys(),'missing goal')
    only_early = sorted(g for g,ws in groups.items() if
                        {p for entries in ws.values() for flags,p in entries if 'strict' in flags} and
                        not any('strict_no_early_repeat' in flags for entries in ws.values() for flags,p in entries))
    same(peer['only_early_repeat_goals'], only_early, 'incorrect goal attribution')
    for name, table in peer['coverage'].items():
        opportunities = {(g,w):len(entries) for g,ws in groups.items() for w,entries in ws.items()}
        matches = [(g,w) for g,ws in groups.items() for w,entries in ws.items() for flags,p in entries if name in flags]
        covered = {g for g,w in matches}
        complete = {g for g in covered if len(groups[g])>1}
        for g,w in opportunities.keys()-set(matches):
            complete.discard(g)
        same(table,dict(requests=len(matches),cells=len(set(matches)),goals=len(covered),every_surface=len(complete)),
             'wrong coverage')
    return (len(groups),sum(len(v) for v in groups.values()),sum(len(v)>1 for v in groups.values()))


def check(card):
    plan, log = a.inputs()
    require(card['roster']==a.PLAN and card['observations']==a.EVENTS and
            card['peers'].keys()==log['observations'].keys(), 'source pins')
    records = {pin(r):r['physical']['process'] for r in a.archive() if len(r['physical']['process']['stable_grips'])==1}
    require(len(records)==1664, 'incomplete source pool')
    requests = {r['request_id']:r for r in plan['requests']}
    for peer, rows in log['observations'].items():
        goals,cells,multi = audit(card['peers'][peer],rows,requests,records)
        starts = {r['start_id'] for r in requests.values() if len(r['predicates'])==1}
        same(card['denominators'],dict(requests=820,excluded_joint=674,goals=goals,cells=cells,
                                       every_surface=multi,starts=len(starts)), 'changed counts')
    require(len(records)==24, 'wrong unmatched pool')


if __name__ == '__main__':
    card = read(a.HERE/'card.json')
    check(card)
    print('independent transitions, clocks, support and uniform subsets OK',pin(card))
