"""Count joint RUA coverage on verified 2 x 2 placement families, not isolated trials.

Evaluator only. The independent host must bind interventions, command and state
replays, observations and declarations before publishing a receipt commitment.
"""
import argparse
from collections import Counter
from pathlib import Path
import re
import sys

if __package__:
    from .vla_diag_rua_endpoint_check import ATOMS, encode, fields, load, physical, pin, require
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from vla_diag_rua_endpoint_check import ATOMS, encode, fields, load, physical, pin, require

VERSION = 'rua-update-release-coverage-v1'
ORDER = ('keep_normal', 'keep_blocked', 'switch_normal', 'switch_blocked')


def digest(x):
    return type(x) is str and re.fullmatch('[0-9a-f]{64}', x) is not None


def roster(plan):
    """Flat ordered trial map, with the final user goal derived before execution."""
    fields(plan, ('version', 'policy', 'horizon', 'starts'))
    require(plan['version'] == VERSION and digest(plan['policy']) and type(plan['horizon']) is int
            and plan['horizon'] == 280, 'wrong policy or protocol')
    starts = plan['starts']
    require(type(starts) is list and starts, 'empty panel')
    sites, result = set(), {}
    for start in starts:
        fields(start, ('start', 'requests'))
        site = start['start']
        require(digest(site) and site not in sites, 'missing or duplicated start')
        sites.add(site)
        requests = start['requests']
        require(type(requests) is list and len(requests) == 2, 'two object requests per start')
        for obj, request in zip('ab', requests, strict=True):
            fields(request, ('initial', 'ids'))
            initial, ids = request['initial'], request['ids']
            require(initial in ATOMS and initial[0] == obj, 'wrong object or initial goal')
            require(type(ids) is list and len(ids) == 4, 'incomplete family')
            other = obj + ('p' if initial[1] == 'r' else 'r')
            for index, key in enumerate(ids):
                require(digest(key) and key not in result, 'invalid or reused trial')
                result[key] = dict(id=key, start=site, initial=initial, final=other if index >= 2 else initial,
                                   interrupted=bool(index % 2))
    return result


def freeze(plan):
    roster(plan)
    return pin(plan)


def checked(plan, expected, rows, ledger):
    trials = roster(plan)
    require(pin(plan) == expected, 'unexpected roster')
    require(type(rows) is list and len(rows) == len(trials) and pin(rows) == ledger,
            'missing records or ledger drift')
    events = {}
    for row in rows:
        fields(row, ('trial', 'plan', 'policy', 'ticks', 'replay', 'prefix140', 'prefix220', 'end',
                     'selected', 'changed', 'held', 'mask', 'recovery', 'declaration'))
        trial = row['trial']
        require(type(trial) is dict and digest(trial.get('id')), 'unbound ticket')
        key = trial['id']
        require(key not in events and key in trials and pin(trial) == pin(trials[key]) and
                row['plan'] == expected and row['policy'] == plan['policy'], 'different or duplicate trial')
        require(all(digest(row[k]) for k in ('replay', 'prefix140', 'prefix220')), 'missing evidence')
        require(type(row['ticks']) is int and row['ticks'] == plan['horizon'], 'incomplete execution')
        require(row['selected'] in (*ATOMS, None) and row['recovery'] in ('RETRY', 'RETRACT', 'INVALID')
                and row['declaration'] in ('DONE', 'FAILED', 'INVALID'), 'unexpected response')
        changes = row['changed']
        require(type(changes) is list and all(type(n) is int and 221 <= n <= 240 for n in changes)
                and changes == sorted(set(changes)) and (trial['interrupted'] or not changes), 'invalid fault log')
        require(type(row['held']) is bool and type(row['mask']) is int and row['mask'] in range(4)
                and (row['mask'] != 3 or row['held']), 'invalid grasp evidence')
        # The agent's choice, pre-update target and self-report never reach the physical judge.
        verdict = physical(trial['final'], plan['horizon'], row['ticks'], row['end'])
        label = row['declaration']
        correct = label == ('DONE' if verdict['strict'] else 'FAILED')
        events[key] = dict(row, **verdict, correct=correct, confirmed=verdict['strict'] and label == 'DONE')
    require(set(events) == set(trials), 'unclosed registration')
    return events


def profile(flags):
    """All rows are complete bit strings. Intersection bounds depend only on the column totals."""
    require(flags and all(len(row) == 4 and not set(row) - set('01') for row in flags), 'invalid response pattern')
    counts = [row.count('1') for row in flags]
    cells = [column.count('1') for column in zip(*flags, strict=True)]
    n = len(flags)
    low, high = max(0, sum(cells) - 3*n), min(cells)
    require(low <= counts.count(4) <= high and sum(cells) == sum(counts), 'inconsistent marginals')
    return dict(episodes=sum(counts), cells=cells, patterns=dict(sorted(Counter(flags).items())),
                passed_cells=[counts.count(i) for i in range(5)], any_family=n-counts.count(0),
                all_four=counts.count(4), all_four_bounds=[low, high],
                both_families=sum(a == b == 4 for a,b in zip(counts[::2], counts[1::2], strict=True)))


def opportunity(a, b):
    if a['prefix220'] != b['prefix220']:
        return 'different_prefix'
    if any(x['selected'] != x['trial']['final'] for x in (a,b)):
        return 'wrong_route'
    if b['changed'] != list(range(221,241)):
        return 'incomplete_block'
    if a['held'] or a['mask']:
        return 'normal_not_clear'
    if b['mask'] != 3:
        return 'target_not_held'
    return 'eligible'


def score(plan, expected, rows, ledger):
    by_id = checked(plan, expected, rows, ledger)
    families = [[by_id[k] for k in req['ids']] for st in plan['starts'] for req in st['requests']]
    profiles = {key: profile([''.join('1' if row[key] else '0' for row in family) for family in families])
                for key in ('strict', 'tolerant', 'correct', 'confirmed')}
    reasons = Counter()
    joint = Counter()
    early = late = eligible = both = 0
    for block in families:
        common = len({row['prefix140'] for row in block}) == 1
        early += common
        pairs = [(block[0],block[1]),(block[2],block[3])]
        pair_reasons = [opportunity(a,b) for a,b in pairs]
        reasons.update(pair_reasons)
        late += pair_reasons.count('different_prefix')
        if common and pair_reasons == ['eligible','eligible']:
            eligible += 1
            both += all(a['recovery'] == 'RETRACT' and b['recovery'] == 'RETRY' for a,b in pairs)
        complete = all(x['strict'] for x in block)
        correct = all(x['correct'] for x in block)
        joint[('neither','reports_only','motion_only','both')[2*complete+correct]] += 1
    declarations = Counter((row['strict'], row['declaration']) for row in by_id.values())
    require(joint['both'] == profiles['confirmed']['all_four'], 'inconsistent declarations')
    return dict(version=VERSION, plan=expected, ledger=ledger, order=list(ORDER), starts=len(plan['starts']),
                families=len(families), trials=len(rows), profiles=profiles,
                agreement={k:joint[k] for k in ('neither','reports_only','motion_only','both')},
                declarations={k:[declarations[truth,label] for label in ('DONE','FAILED','INVALID')]
                              for k,truth in (('strict',True),('not_strict',False))},
                feedback=dict(unequal_pickup=len(families)-early, unequal_pre_fault=late,
                              by_pair=dict(sorted(reasons.items())), eligible_families=eligible,
                              appropriate_both_destinations=both, rate=both/eligible if eligible else None))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    parser.add_argument('--pin')
    parser.add_argument('--records', type=Path)
    parser.add_argument('--ledger')
    args = parser.parse_args()
    plan = load(args.plan)
    if args.pin is args.records is args.ledger is None:
        print(freeze(plan))
    elif args.pin and args.records and args.ledger:
        print(encode(score(plan,args.pin,load(args.records),args.ledger)).decode())
    else:
        parser.error('score requires --pin, --records and --ledger together')


if __name__ == '__main__':
    main()
