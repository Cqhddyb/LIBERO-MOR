"""Account for fixed-duration Hybrid actions executed as a confirmed prefix.

Input assumptions: every action in the observed prefix was independently
acknowledged in order. No skipped blocks, early success, retries of a grant,
or resumptions. One skill grant per S block; D is direct control. A timeout
can leave at most one partial (or issued but unstarted) block. Callback totals
never establish per-block identity, timing, or motion success.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

SCHEMA = 'rua-fixed-grant-delivery-v1'
SIDES = ('left', 'right')


def need(ok, why):
    if not ok:
        raise ValueError(why)


def pin(doc):
    raw = json.dumps(doc, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    return sha256(raw).hexdigest()


def read(path):
    def unique(pairs):
        need(len(dict(pairs)) == len(pairs), 'duplicate JSON key')
        return dict(pairs)
    return json.loads(Path(path).read_bytes(), object_pairs_hook=unique)


def fields(d, names):
    need(type(d) is dict and set(d) == set(names.split()), 'wrong fields')


def name(s):
    return type(s) is str and re.fullmatch('[A-Za-z0-9_-]{1,96}', s) is not None


def digest(s):
    return type(s) is str and re.fullmatch('[0-9a-f]{64}', s) and s != '0'*64


def freeze(plan):
    fields(plan, 'schema protocol block cut branches pairs')
    b, cut, branches = plan['block'], plan['cut'], plan['branches']
    need(plan['schema'] == SCHEMA and digest(plan['protocol']), 'missing protocol commitment')
    need(type(b) is type(cut) is int and b > 0 and cut >= 0 and cut % b == 0, 'invalid block or cut')
    need(type(branches) is dict and branches, 'missing branches')
    for choice, roles in branches.items():
        need(name(choice) and type(roles) is str and roles and set(roles) <= {'S','D'} and
             b*len(roles) > cut, 'bad role sequence')
    need(len({(len(v), v[:cut//b]) for v in branches.values()}) == 1, 'branch-dependent prefix or horizon')
    need(type(plan['pairs']) is list and plan['pairs'], 'empty comparison')
    keys, cases = set(), set()
    for pair in plan['pairs']:
        fields(pair, 'case left right')
        need(name(pair['case']) and pair['case'] not in cases, 'reused case')
        cases.add(pair['case'])
        for side in SIDES:
            key = pair[side]
            need(name(key) and key not in keys, 'missing or repeated trial')
            keys.add(key)
    return pin(plan)


def _one(plan, row):
    fields(row, 'key evidence decision ticks direct_ticks grants returns')
    action = row['decision']
    need(name(action) and action in plan['branches'], 'must have an observed admitted branch')
    roles, b, cut = plan['branches'][action], plan['block'], plan['cut']
    n, issued = row['ticks'], row['grants']
    need(all(type(row[k]) is int and row[k] >= 0 for k in ('ticks','direct_ticks','grants','returns'))
         and cut <= n <= b*len(roles) and row['returns'] <= issued, 'invalid prefix, grants or returns')
    whole, rem = divmod(n, b)
    next_skill = whole < len(roles) and roles[whole] == 'S'
    started = roles[:whole].count('S') + int(rem > 0 and next_skill)
    zero = issued - started
    need(0 <= zero <= int(not rem and next_skill), 'impossible grant count under prefix contract')

    def window(start):
        offset = start // b
        skill = roles[offset:].count('S')
        complete = roles[offset:whole].count('S')
        partial = int(rem > 0 and next_skill)
        count = complete + partial + zero
        confirmed = complete*b + partial*rem
        direct = n - start - confirmed
        planned = (len(roles)-offset)*b
        return dict(planned_ticks=planned, acknowledged_ticks=n-start, missing_ticks=planned-(n-start),
                    planned_direct_ticks=planned-b*skill, direct_ticks=direct,
                    planned_skill_ticks=skill*b, skill_ticks=confirmed,
                    planned_grants=skill, issued=count, not_issued=skill-count, zero_ticks=zero,
                    partial=partial, full=complete, partial_ticks=partial*rem,
                    missing_unissued_ticks=b*(skill-count), missing_issued_ticks=b*count-confirmed)

    total = window(0)
    need(total['direct_ticks'] == row['direct_ticks'] and total['issued'] == issued, 'wrong writer or prefix')
    return dict(key=row['key'], decision=action, all=total, after=window(cut), returns=row['returns'])


def _sum(rows):
    result = dict(trials=len(rows), returns=sum(r['returns'] for r in rows))
    for k in ('all', 'after'):
        w = result[k] = {f:sum(r[k][f] for r in rows) for f in rows[0][k]}
        need(w['planned_grants'] == w['full'] + w['partial'] + w['zero_ticks'] + w['not_issued'] and
             w['planned_skill_ticks'] == w['skill_ticks'] + w['missing_unissued_ticks'] + w['missing_issued_ticks'] and
             w['acknowledged_ticks'] == w['skill_ticks'] + w['direct_ticks'], 'inconsistent delivery accounting')
    return result


def grade(plan, ledger, expected_plan, expected_ledger):
    need(freeze(plan) == expected_plan, 'plan changed')
    fields(ledger, 'plan rows')
    rows = ledger['rows']
    need(ledger['plan'] == expected_plan and pin(ledger) == expected_ledger and type(rows) is list
         and len(rows) == 2*len(plan['pairs']), 'wrong ledger or missing trial')
    indexed, evidence = {}, set()
    for r in rows:
        result = _one(plan, r)
        need(name(r['key']) and r['key'] not in indexed and digest(r['evidence']) and r['evidence'] not in evidence,
             'reused trial or source')
        indexed[r['key']] = result
        evidence.add(r['evidence'])
    need(set(indexed) == {r[s] for r in plan['pairs'] for s in SIDES}, 'different assignments')
    arms = {s:[indexed[r[s]] for r in plan['pairs']] for s in SIDES}
    same = [a['decision'] == b['decision'] for a,b in zip(arms['left'],arms['right'],strict=True)]
    paired = None
    if all(same):
        # Never drop the disagreements and present the rest as a full matched comparison.
        deltas = [b['after']['acknowledged_ticks']-a['after']['acknowledged_ticks']
                  for a,b in zip(arms['left'],arms['right'],strict=True)]
        paired = dict(more=sum(n>0 for n in deltas), equal=deltas.count(0), fewer=sum(n<0 for n in deltas),
                      after_ticks_right_minus_left=sum(deltas))
    return dict(schema=SCHEMA, plan=expected_plan, ledger=expected_ledger, pairs=len(same), same_decision=sum(same),
                paired=paired, sides={s:_sum(arms[s]) for s in SIDES}, trials=indexed,
                callback_identity_checked=False, callback_timing_checked=False, task_score=None)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    modes = p.add_subparsers(dest='mode', required=True)
    modes.add_parser('freeze').add_argument('plan', type=Path)
    report = modes.add_parser('grade')
    report.add_argument('plan', type=Path)
    report.add_argument('ledger', type=Path)
    report.add_argument('--plan-pin', required=True)
    report.add_argument('--ledger-pin', required=True)
    args = p.parse_args()
    if args.mode == 'freeze':
        print(freeze(read(args.plan)))
    else:
        result = grade(read(args.plan), read(args.ledger), args.plan_pin, args.ledger_pin)
        print(json.dumps(result, sort_keys=True, indent=2))
