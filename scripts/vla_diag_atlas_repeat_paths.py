"""Which measured placement goals have a strict finish without an earlier repeat?

Evaluator-side, clean Atlas singles only. These are paths, not a retry ablation.
The caller supplies independently pinned plans/events and raw, replay-verified
single-placement receipts. No model code, simulator, network or pickle is used.
"""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
from math import comb, isfinite, prod
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vla_diag_atlas_outcomes as base
from vla_diag_atlas_outcomes import encode, pin, read, require

PATHS = ('neither', 'close_only', 'grip_only', 'both')
MEASURES = ('strict', 'strict_no_early_repeat', 'strict_no_repeat_anytime',
            'first_pass', 'tolerant', 'strict_only', 'tolerant_only', 'light_contact')


def second(seq):
    require(type(seq) is list and all(type(v) is int and 3 <= v <= 280 for v in seq)
            and all(b-a >= 6 for a, b in zip(seq, seq[1:])), 'invalid confirmed onsets')
    return seq[1] if len(seq) >= 2 else None


def path_at(c, g, t):
    """Index the two *second* confirmations at or before t, not eventual counts."""
    return PATHS[int(c is not None and c <= t) + 2*int(g is not None and g <= t)]


def clock(span):
    if span is None:
        return None
    wall, wait, sim = (span[k] for k in ('wall_s', 'blocked_s', 'sim_s'))
    require(all(type(v) in (int, float) and isfinite(v) for v in (wall, wait, sim)) and
            0 < wait <= wall and wait == span['request_union_s'] == span['request_sum_s'] and
            span['nonblocking_inflight_s'] == span['inflight_calls'] == 0 and
            abs(sim - span['ticks']/20) < 1e-6 and abs(span['wall_minus_sim_s'] - (wall-sim)) < 1e-8,
            'not synchronous 20 Hz control')
    return dict(ticks=span['ticks'], calls=span['complete_calls'], wall_ns=round(wall*1e9),
                blocked_ns=round(wait*1e9))


def trace(r, e, row):
    physical = row['physical']
    require(row['condition'] == 'clean' and row['key'] == e['key'] and pin(row) == e['raw'] and
            row['replay'] == pin(physical) == e['replay'], 'wrong trial or unbound evidence')
    p = physical['process']
    term, qual, impacts = p['terminal'], p['quality'], p['collateral']
    target = r['predicates'][0][1]
    require(len(r['predicates']) == 1 and set(p['stable_grips']) == {target} and
            p['protocol'] == 'atlas-process-v1' and term['horizon'] == 280, 'wrong target or protocol')
    closes, grips = p['close_segments'], p['stable_grips'][target]
    c, g = second(closes), second(grips)
    require(term['grasp_first'] == next(iter(grips), None) and p['extra_close'] is (c is not None) and
            p['regrasp'] is (g is not None), 'repeat flags contradict the trace')
    t = term['strict_first']
    spans = row['online']['clock']
    require(encode([clock(spans['first_strict']), clock(spans['full'])]) == encode([e['first'], e['full']]) and
            encode(t) == encode(e['first'] and e['first']['ticks']) and term['followed'] is (e['strict20'] is not None)
            and term['strict20'] is e['strict20'] and term['other_run3'] is e['other_run3'], 'changed confirmation')
    contacts = term['terminal_contact_steps']
    touched, bodies = impacts['contact_ticks'], impacts['by_body']
    require(type(touched) is int and 0 <= touched <= 280 and type(bodies) is dict and bodies and
            target not in bodies and type(contacts) is dict and type(term['goal_maintained']) is bool and
            all(type(v) is int and 1 <= v <= 10 for v in contacts.values()) and
            all(type(b['contact_ticks']) is int and 0 <= b['contact_ticks'] <= touched and
                all(type(x) in (float, int) and isfinite(x) and x >= 0 for x in (b['max_mm'], b['max_deg'])) and
                b['within_limits'] is (max(b['max_mm'], b['max_deg']) <= 10+1e-9) for b in bodies.values()) and
            touched <= sum(b['contact_ticks'] for b in bodies.values()), 'invalid bystander evidence')
    minimal = touched <= 2 and all(b['within_limits'] for b in bodies.values())
    strict = term['goal_maintained'] and not contacts
    tolerant = term['goal_maintained'] and target not in contacts and minimal
    require(impacts['minimal_effect'] is minimal and p['targets_released'] is (target not in contacts) and
            term['strict'] is strict is e['strict'] and qual['tolerant'] is tolerant is e['tolerant'],
            'changed endpoint')
    tags = dict(first_pass=strict and tolerant and touched == 0 and len(closes) == len(grips) == 1,
                with_extra_close=tolerant and c is not None, with_regrasp=tolerant and g is not None,
                with_light_contact=tolerant and touched > 0)
    require(encode({k: qual[k] for k in base.TAGS}) == encode(tags) == encode(e['quality']), 'changed quality tags')
    return c, g


def classify(e, c, g):
    t = e['first'] and e['first']['ticks']
    s, low = e['strict'], e['tolerant']
    key = 'strict' if s else 'lost' if t is not None else 'never'
    before = path_at(c, g, t) if t is not None else None
    full = path_at(c, g, 280)
    flags = dict(strict=s, strict_no_early_repeat=s and before == 'neither',
                 strict_no_repeat_anytime=s and full == 'neither', first_pass=e['quality']['first_pass'],
                 tolerant=low, strict_only=s and not low, tolerant_only=low and not s,
                 light_contact=e['quality']['with_light_contact'])
    return dict(group=key, before=before, full=full, flags=flags, event=e)


def strata(rows):
    """Disjoint transition cells. For a never-confirmed episode there is no prefix."""
    bins = defaultdict(list)
    for r in rows:
        bins[r['group'], r['before'], r['full']].append(r['event'])
    out = []
    for (group, before, full), events in sorted(bins.items()):
        out.append(dict(outcome=group, at_confirmation=before, at_end=full, requests=len(events),
                        prefix=base.times(e['first'] for e in events), total=base.times(e['full'] for e in events),
                        held20=base.rate(sum(e['strict20'] is True for e in events),
                                         sum(e['strict20'] is not None for e in events))))
    return out


def surface(rows):
    hits = Counter(r['before'] for r in rows if r['flags']['strict'])
    return dict(n=len(rows), paths={k:hits[k] for k in PATHS},
                **{m:sum(r['flags'][m] for r in rows) for m in MEASURES})


def coverage(cells, m):
    all_cells = [c for group in cells for c in group]
    multi = [group for group in cells if len(group) > 1]
    return dict(requests=sum(c[m] for c in all_cells), cells=sum(c[m] > 0 for c in all_cells),
                goals=sum(any(c[m] for c in group) for group in cells),
                every_surface=sum(all(c[m] for c in group) for group in multi))


def chance(group, m, k):
    # One independent uniform subset per surface, shared across criteria.
    require(type(k) is int and k >= 1 and group and all(k <= c['n'] for c in group), 'unequal support')
    misses = [Fraction(comb(c['n'] - c[m], k), comb(c['n'], k)) for c in group]
    return 1-prod(misses), prod(1-q for q in misses)


def balanced(cells, k):
    result = {}
    for m in MEASURES[:5]:
        pairs = [chance(group, m, k) for group in cells]
        result[m] = dict(any_goal=sum(a for a, b in pairs),
                         every_surface=sum((b for (a,b), group in zip(pairs, cells) if len(group) > 1), Fraction()))
    # These are nested events on identical subsets; do not multiply marginal probabilities.
    result['strict_repeat_gap'] = {
        metric:value - result['strict_no_early_repeat'][metric] for metric, value in result['strict'].items()}
    return dict(k=k, expected={m:{name:str(value) for name, value in d.items()} for m, d in result.items()})


def peer_card(goals, rows):
    cells, details = [], []
    for predicate, ws in sorted(goals.items()):
        by_surface = {w:surface([rows[rid] for rid in ids]) for w, ids in sorted(ws.items())}
        paths = [k for k in PATHS if any(c['paths'][k] for c in by_surface.values())]
        cells.append(list(by_surface.values()))
        details.append(dict(predicate=list(predicate), strict_paths=paths, surfaces=by_surface))
    min_n = min(c['n'] for group in cells for c in group)
    repeat_goals = [d['predicate'] for d in details if d['strict_paths'] and 'neither' not in d['strict_paths']]
    strict = [r for r in rows.values() if r['flags']['strict']]
    prefixes = {}
    for key, repeat in (('early_repeat', True), ('no_early_repeat', False)):
        events = [r['event'] for r in strict if (r['before'] != 'neither') == repeat]
        prefixes[key] = dict(n=len(events), through_confirmation=base.times(e['first'] for e in events),
                             total=base.times(e['full'] for e in events))
    return dict(coverage={m:coverage(cells, m) for m in MEASURES},
                only_early_repeat_goals=repeat_goals, strict_clocks=prefixes,
                strata=strata(rows.values()), by_goal=details,
                balanced=[balanced(cells, k) for k in range(1, min_n+1)])


def score(plan, plan_pin, events, events_pin, trials):
    require(pin(events) == events_pin, 'changed event log')
    roster, data = base.bind(plan, plan_pin, events)
    singles = {rid:r for rid, r in roster.items() if len(r['predicates']) == 1}
    require(singles, 'no single-placement requests')
    lookup = {peer[rid]['key']:(name, rid) for name, peer in data.items() for rid in singles}
    rows = {name:{} for name in data}
    for row in trials:
        require(row['key'] in lookup, 'unexpected or repeated trial')
        name, rid = lookup.pop(row['key'])
        e = data[name][rid]
        rows[name][rid] = classify(e, *trace(singles[rid], e, row))
    require(not lookup, 'incomplete trial ledger')
    goals = defaultdict(lambda:defaultdict(list))
    for rid, r in singles.items():
        goals[tuple(r['predicates'][0])][r['arena']].append(rid)
    n = dict(requests=len(singles), excluded_joint=len(roster)-len(singles),
             starts=len({r['start_id'] for r in singles.values()}), goals=len(goals),
             cells=sum(map(len, goals.values())), every_surface=sum(len(g) > 1 for g in goals.values()))
    return dict(schema='atlas-repeat-paths-v1', roster=plan_pin, observations=events_pin, denominators=n,
                peers={p:peer_card(goals, rs) for p, rs in rows.items()})


def display(card):
    print('per peer', card['denominators'])
    for name, results in card['peers'].items():
        for label, counts in results['coverage'].items():
            print(name, label, counts)
        print(name, 'goals observed only via early repeats:', results['only_early_repeat_goals'])
        for row in results['balanced']:
            v = row['expected']
            print(name, 'draws per cell', row['k'], '| expected goals with a strict finish',
                  round(float(Fraction(v['strict']['any_goal'])), 3), '| only via early repeats',
                  round(float(Fraction(v['strict_repeat_gap']['any_goal'])), 3))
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
        require(encode(card) == encode(read(args.check)), 'changed card')
    if args.out:
        with args.out.open('xb') as f:
            f.write(encode(card)+b'\n')
    display(card)
