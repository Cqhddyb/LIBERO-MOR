"""Regrade a complete Atlas single-placement quartet against all four labels.

Offline only. Regrading a measured terminal window is not a new rollout. The
requested strict, first-confirmation and low-impact judgments stay unchanged.
"""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vla_diag_atlas as bank
import vla_diag_atlas_low as low
import vla_diag_atlas_outcomes as base
from vla_diag_atlas_language import ATOMS, foil
from vla_diag_atlas_outcomes import encode, pin, read, require
from vla_diag_atlas_repeat_paths import trace

SCHEMA = 'atlas-instruction-specificity-v1'
AXES = ('target', 'destination')
LABELS = ('requested', *AXES, 'both')
FAILURES = (*AXES, 'both', 'multiple_others', 'predicate_with_contact', 'no_predicate')
PAIR = ('follows', 'reversed', 'fixed_left', 'fixed_right', 'multiple', 'unresolved')


@dataclass(frozen=True)
class Window:
    goal: str
    predicates: frozenset[str]
    supported: frozenset[str]
    strict: frozenset[str]
    confirmed: bool


def labels(goal):
    return dict(zip(LABELS, (goal, foil(goal, 'target'), foil(goal, 'destination'),
                            foil(foil(goal, 'target'), 'destination')), strict=True))


def decode(goal, endpoint, term):
    """Bit 0 = native predicate. Bit 1 = direct contact, not finger release."""
    cols = endpoint['window']
    require(goal in ATOMS and type(cols) is list and len(cols) == 4 and
            all(type(c) is str and re.fullmatch('[0-3]{10}', c) for c in cols), 'invalid four-way window')
    pred = {g: set(c) <= {'1', '3'} for g, c in zip(ATOMS, cols, strict=True)}
    support = {g: c == '3'*10 for g, c in zip(ATOMS, cols, strict=True)}
    require(encode([pred, support]) == encode([endpoint['predicates'], endpoint['supported']]),
            'endpoint contradicts terminal columns')
    contacts = term['terminal_contact_steps']
    require(type(contacts) is dict and all(type(x) is int and 1 <= x <= 10 for x in contacts.values()),
            'bad terminal contact counts')
    strict = frozenset(g for g in ATOMS if pred[g] and not contacts)
    first = term['strict_first']
    require(term['horizon'] == 280 and term['goal_maintained'] is pred[goal] and term['strict'] is (goal in strict) and
            (first is None or (type(first) is int and 10 <= first <= 280)) and
            (first is not None or goal not in strict) and
            term['endpoint_strict_loss'] is (None if first is None else goal not in strict),
            'original strict or loss disagreement')
    return Window(goal, frozenset(g for g in ATOMS if pred[g]),
                  frozenset(g for g in ATOMS if support[g]), strict, first is not None)


def design(roster):
    """Check actual grounding, not just the order of columns or filenames."""
    groups = defaultdict(dict)
    for rid, r in roster.items():
        if len(r['predicates']) != 1:
            continue
        scene = bank.SCENES.get(r['scene_id']) or low.SCENES.get(r['scene_id'])
        suffix = re.search(r'--s([0-4])--(ap|ar|bp|br)$', rid)
        require(scene and suffix, 'unknown Atlas placement')
        goal = suffix[2]
        meta, _ = scene.compile(int(suffix[1]), goal)
        require(all(v == meta[k] for k, v in r.items() if k not in ('prompt', 'source')) and
                r['prompt'] == meta['instruction'], 'instruction or physical identity drift')
        group = groups[r['start_id']]
        require(goal not in group, 'duplicate assignment')
        group[goal] = rid
    require(groups and all(set(g) == set(ATOMS) for g in groups.values()), 'complete quartets required')
    return groups


def validated(plan, plan_pin, events, events_pin, trials):
    require(pin(events) == events_pin, 'event log changed')
    roster, data = base.bind(plan, plan_pin, events)
    groups = design(roster)
    expected = {d[rid]['key']: (peer, start, g, rid) for peer, d in data.items()
                for start, group in groups.items() for g, rid in group.items()}
    rows = {peer: defaultdict(dict) for peer in data}
    for row in trials:
        require(row['key'] in expected, 'unknown or repeated raw trial')
        peer, start, g, rid = expected.pop(row['key'])
        event = data[peer][rid]
        trace(roster[rid], event, row)  # Binds commands, physical replay, clock and process labels.
        ph = row['physical']
        require(all(base.digest(ph[k]) for k in ('commands_sha256', 'states_sha256', 'end')) and
                row['goal'] == g and row['effect'] is None and ph['endpoint']['language'] is None and
                row['online']['changed_frames'] == row['online']['changed_queries'] == [] and
                row['online']['query_ticks'] == list(range(1, 281, plan['peers'][peer]['block'])),
                'wrong target, intervention or schedule')
        rows[peer][start][g] = decode(g, ph['endpoint'], ph['process']['terminal'])
    require(not expected, 'missing trial')
    rooms = {start: roster[group['ap']]['arena'] for start, group in groups.items()}
    return rooms, rows


def failure(row):
    require(row.goal not in row.strict, 'not a failure')
    if not row.strict:
        return 'predicate_with_contact' if row.predicates else 'no_predicate'
    if len(row.strict) > 1:
        return 'multiple_others'
    return next(label for label, g in labels(row.goal).items() if g in row.strict)


def classify(left, right):
    """Compare only the two instructions on this edge. Cross-axis hits stay separate."""
    pair = {left.goal, right.goal}
    a, b = left.strict & pair, right.strict & pair
    if not a or not b:
        return 'unresolved'
    if len(a) > 1 or len(b) > 1:
        return 'multiple'
    if a == b:
        return 'fixed_left' if left.goal in a else 'fixed_right'
    return 'follows' if left.goal in a else 'reversed'


def counts(names, values):
    bins = Counter(values)
    require(bins.keys() <= set(names), 'unrecognized category')
    return {k: bins[k] for k in names}


def pairs(groups, axis):
    edges = [(g, foil(g, axis)) for g in ATOMS if g < foil(g, axis)]
    rows = [(group[x], group[y]) for group in groups for x, y in edges]
    bins = counts(PAIR, (classify(l, r) for l, r in rows))
    both = sum(l.goal in l.strict and r.goal in r.strict for l, r in rows)
    unique = sum(l.strict == {l.goal} and r.strict == {r.goal} for l, r in rows)
    clear = len(rows) - bins['unresolved'] - bins['multiple']
    def difference(group):
        d = sum((g in row.strict) - (foil(g, axis) in row.strict) for g, row in group.items())
        return 'higher' if d > 0 else 'lower' if d < 0 else 'equal'
    return dict(n=len(rows), both_pass=both, exclusive_all_four=unique, response=bins,
                follows_given_resolved=base.rate(bins['follows'], clear),
                original_vs_swap_starts=counts(('higher', 'equal', 'lower'), map(difference, groups)))


def summarize(groups):
    """One entry per received instruction. No pseudo-trials for off-diagonal labels."""
    groups = list(groups)
    require(groups and all(set(q) == set(ATOMS) and all(q[g].goal == g for g in ATOMS) for q in groups),
            'broken quartet')
    rows = [q[g] for q in groups for g in ATOMS]
    def crossed(field):
        return {label: sum(labels(r.goal)[label] in getattr(r, field) for r in rows) for label in LABELS}
    strict = crossed('strict')
    missed = [r for r in rows if r.goal not in r.strict]
    failures = {name: counts(FAILURES, (failure(r) for r in sample)) for name, sample in (
        ('all', missed), ('lost', [r for r in missed if r.confirmed]),
        ('never', [r for r in missed if not r.confirmed]))}
    matrix = [[sum(h in q[g].strict for q in groups) for h in ATOMS] for g in ATOMS]
    return dict(requests=len(rows), starts=len(groups), strict=strict, supported=crossed('supported'),
                strict_matrix=matrix, uniform_assignment=base.rate(sum(strict.values()), 4*len(rows)),
                failures=failures, pairs={a: pairs(groups, a) for a in AXES})


def score(plan, plan_pin, events, events_pin, trials, *, profile_starts=None):
    rooms, data = validated(plan, plan_pin, events, events_pin, trials)
    if profile_starts is not None:
        require(isinstance(profile_starts, (set, frozenset)) and profile_starts and
                profile_starts <= rooms.keys(), 'unknown profile subset')

    def report(groups):
        record = dict(full=summarize(groups.values()), surfaces={
            room: summarize(groups[k] for k in rooms if rooms[k] == room) for room in sorted(set(rooms.values()))})
        if profile_starts is not None:
            record['profiles'] = summarize(groups[k] for k in profile_starts)
        return record

    return dict(schema=SCHEMA, order=list(ATOMS), plan=plan_pin, events=events_pin,
                excluded_joint=len(plan['requests']) - 4*len(rooms),
                peers={p: report(q) for p, q in data.items()})


def display(doc):
    for name, peer in doc['peers'].items():
        r = peer['full']
        print(name, '| measured requests:', r['requests'], '| strict labels:', r['strict'])
        print('  actual strict failures:', r['failures']['all'])
        for axis in AXES:
            a = r['pairs'][axis]
            print('  reciprocal', axis, f"{a['response']['follows']}/{a['n']}",
                  '| across all four labels:', a['exclusive_all_four'])
    print('card', pin(doc))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('plan', 'events', 'trials'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--plan-pin', required=True)
    parser.add_argument('--events-pin', required=True)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    result = score(read(args.plan), args.plan_pin, read(args.events), args.events_pin, read(args.trials))
    if args.out:
        with args.out.open('xb') as out:
            out.write(encode(result)+b'\n')
    display(result)
