"""Account for exact-tick delegations independently of the policy or task judge.

A trusted host must track grants and record through which tick ALL events were
observed (including terminal callbacks). No wall-clock or skill-success claims.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

SCHEMA = 'rua-exact-handback-v1'


def need(ok, why):
    if not ok:
        raise ValueError(why)


def fields(row, keys):
    need(type(row) is dict and set(row) == set(keys.split()), 'missing or extra evidence field')


def integer(t):
    return type(t) is int and t >= 0


def identity(key):
    return type(key) is str and re.fullmatch('[a-zA-Z0-9_-]{1,96}', key) is not None


def pin(x):
    return sha256(json.dumps(x, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def read(path):
    def unique(items):
        need(len(dict(items)) == len(items), 'duplicate JSON field')
        return dict(items)
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def schedule(plan):
    fields(plan, 'schema episodes')
    need(plan['schema'] == SCHEMA and type(plan['episodes']) is list and plan['episodes'], 'empty or wrong plan')
    episodes, obligations = {}, {}
    for ep in plan['episodes']:
        fields(ep, 'episode slot budget grants')
        name, limit = ep['episode'], ep['budget']
        need(identity(name) and name not in episodes and integer(ep['slot']) and integer(limit) and limit > 0
             and type(ep['grants']) is list, 'bad episode or slot')
        episodes[name] = ep
        last = 0
        for g in ep['grants']:
            fields(g, 'grant start due')
            key, start, due = g['grant'], g['start'], g['due']
            need(identity(key) and key not in obligations and integer(start) and integer(due)
                 and last <= start < due <= limit, 'reused grant or incompatible exact interval')
            obligations[key] = (ep, g)
            last = due
    return episodes, obligations


def freeze(plan):
    schedule(plan)
    return pin(plan)


def tick_coverage(due, returned, budget, through):
    """For one episode with observed issued deadlines but no per-return identity.

    Collapse neither duplicate notices nor a missing notice replaced by a copy.
    Never ascribe individual identity to unkeyed timestamps.
    """
    need(integer(through) and integer(budget) and 0 <= through <= budget and budget > 0, 'bad horizon')
    need(type(due) is list and all(integer(t) and 0 < t <= budget for t in due)
         and due == sorted(set(due)), 'deadlines must be unique and ordered within an episode')
    need(type(returned) is list and all(integer(t) and t <= through for t in returned), 'invalid return tick')
    observed = {t for t in due if t <= through}
    ticks = Counter(returned)
    exact = {t for t in observed if ticks[t] == 1}
    return dict(issued=len(due), due=len(observed), not_yet_due=len(due)-len(observed),
                notices=len(returned), exactly_once=len(exact), with_budget_left=sum(t < budget for t in exact),
                terminal=int(budget in exact), missing=len(observed - ticks.keys()),
                repeated_due_ticks=sum(ticks[t] > 1 for t in observed),
                extra_notices=sum(max(0, ticks[t]-1) for t in observed),
                off_schedule=sum(n for t,n in ticks.items() if t not in observed), identity_checked=False)


def grade(plan, ledger, commitment):
    episodes, obligations = schedule(plan)
    fields(ledger, 'plan coverage returns')
    need(commitment == ledger['plan'] == pin(plan), 'plan not independently committed')
    need(type(ledger['coverage']) is type(ledger['returns']) is list, 'expected complete arrays')
    coverage, issued = {}, set()
    for row in ledger['coverage']:
        fields(row, 'episode through issued')
        e, t, keys = row['episode'], row['through'], row['issued']
        need(identity(e) and e in episodes and e not in coverage and integer(t) and t <= episodes[e]['budget']
             and type(keys) is list and all(map(identity, keys)), 'invalid observation coverage')
        possible = [g['grant'] for g in episodes[e]['grants'] if g['start'] <= t]
        need(keys == possible[:len(keys)], 'issued IDs must be an observed prefix for this episode')
        coverage[e] = t
        issued.update(keys)
    need(coverage.keys() == episodes.keys(), 'do not drop a scheduled episode')
    notices = defaultdict(list)
    for event in ledger['returns']:
        fields(event, 'episode slot grant tick')
        need(identity(event['grant']) and identity(event['episode']) and integer(event['slot'])
             and integer(event['tick']), 'invalid hand-back record')
        if event['episode'] in coverage:
            need(event['tick'] <= coverage[event['episode']], 'notice after observation cut')
        notices[event['grant']].append(event)
    counts = dict.fromkeys(('not_issued', 'not_yet_due', 'missing', 'duplicate', 'misbound', 'early', 'late',
                            'on_time_with_budget', 'on_time_terminal'), 0)
    detail = {}
    premature_notices = 0
    for key, (ep, grant) in obligations.items():
        e, t = ep['episode'], grant['due']
        events = notices.get(key, [])
        if key not in issued:
            status = 'not_issued'
        elif coverage[e] < t:
            status = 'not_yet_due'
            premature_notices += len(events)
        elif not events:
            status = 'missing'
        elif len(events) != 1:
            status = 'duplicate'
        elif (events[0]['episode'], events[0]['slot']) != (e, ep['slot']):
            status = 'misbound'
        elif events[0]['tick'] < t:
            status = 'early'
        elif events[0]['tick'] > t:
            status = 'late'
        else:
            status = 'on_time_terminal' if t == ep['budget'] else 'on_time_with_budget'
        counts[status] += 1
        detail[key] = status
    due = len(issued) - counts['not_yet_due']
    ok = counts['on_time_with_budget'] + counts['on_time_terminal']
    unknown = sum(len(v) for key,v in notices.items() if key not in obligations)
    unissued = sum(len(v) for key,v in notices.items() if key in obligations and key not in issued)
    truncated = sum(t < episodes[e]['budget'] for e,t in coverage.items())
    return dict(plan=commitment, ledger=pin(ledger), episodes=len(episodes), truncated=truncated,
                scheduled=len(obligations), issued=len(issued), due=due, notices=len(ledger['returns']),
                unknown_notices=unknown, unissued_notices=unissued, not_yet_due_notices=premature_notices,
                on_time=ok, rate_among_due=ok / due if due else None, counts=counts, by_grant=detail,
                clean_complete=(None if not due or truncated or len(obligations) != due else
                                ok == due and not (unknown or unissued or premature_notices)),
                identity_checked=True, task_score=None)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='op', required=True)
    for mode in ('freeze', 'grade'):
        p = sub.add_parser(mode)
        p.add_argument('plan', type=Path)
        if mode == 'grade':
            p.add_argument('ledger', type=Path)
            p.add_argument('--pin', required=True)
    args = parser.parse_args()
    plan = read(args.plan)
    if args.op == 'freeze':
        print(freeze(plan))
    else:
        print(json.dumps(grade(plan, read(args.ledger), args.pin), sort_keys=True, allow_nan=False))
