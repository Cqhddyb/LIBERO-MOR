"""Check the older tick-only evidence separately from new keyed controls."""
import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / 'codex-229-rua-live-fleet-parity'
sys.path[:0] = [str(HERE.parents[2] / 'scripts'), str(SOURCE)]
import independent229
import vla_diag_rua_fleet as fleet
from vla_diag_rua_handback import SCHEMA, freeze, grade, need, pin, read, tick_coverage

RECEIPTS = {'pilot': '23dd1a42d5a6aea93f0a471eddc233ba9eb4f50182ba7ac78066e8a595d66208',
            'transfer': 'a3edc2809c521f2e66b175c7ea38321aaddd0ce41112f6f05576324c4728a380'}


def recount(split):
    plan = read(SOURCE / (split + '-plan.json'))
    data = fleet.read(SOURCE / ('pilot.json' if split == 'pilot' else 'transfer.json.gz'))
    need(pin(data) == RECEIPTS[split], 'unknown collection')
    reader = fleet.score(plan, data)
    independent = independent229.audit(split, data)
    panels = {}
    for mode in ('serial', 'fleet'):
        totals = Counter()
        episodes = [row for wave in data['waves'] for row in wave[mode]]
        for row in episodes:
            trace = row['trace']
            # The experiment fixes one exact grant per S block. A direct block is not a grant.
            writers = trace['writers']
            need(len(writers) == 14 and set(writers) <= {'S', 'D'}, 'unknown control schedule')
            due = [20 * i for i, owner in enumerate(writers, 1) if owner == 'S']
            counts = tick_coverage(due, trace['returned'], 280, 280)
            need(not counts.pop('identity_checked'), 'unexpected callback identities')
            totals.update(counts)
        arm = reader['modes'][mode]
        need(len(episodes) == arm['runs'] and totals['notices'] == arm['returns']
             and totals['issued'] * 20 + arm['direct_ticks'] == 280 * len(episodes), 'host ledger mismatch')
        panels[mode] = dict(episodes=len(episodes), identity_checked=False, **totals)
    need(sum(v['notices'] for v in panels.values()) == independent['returns']
         and sum(v['episodes'] for v in panels.values()) == independent['episodes'], 'independent count mismatch')
    return dict(receipts=pin(data), modes=panels)


def fixture():
    eps = []
    for slot, name in enumerate(('left', 'right')):
        grants = [dict(grant=f'{name}-{i}', start=i, due=i+2) for i in (0, 2, 4)]
        eps.append(dict(episode=name, slot=slot, budget=6, grants=grants))
    plan = dict(schema=SCHEMA, episodes=eps)
    coverage = [dict(episode=e['episode'], through=6, issued=[g['grant'] for g in e['grants']]) for e in eps]
    notices = [dict(episode=e['episode'], slot=e['slot'], grant=g['grant'], tick=g['due'])
               for e in eps for g in e['grants']]
    return plan, dict(plan=freeze(plan), coverage=coverage, returns=notices)


def controls():
    plan, original = fixture()
    panels = {}
    for name in ('clean', 'replace_one', 'swap_same_tick', 'stale', 'one_tick_late', 'one_tick_early', 'cut'):
        data = deepcopy(original)
        items = data['returns']
        if name == 'replace_one':
            items[0] = items[1].copy()
        if name == 'swap_same_tick':
            items[0]['grant'], items[3]['grant'] = items[3]['grant'], items[0]['grant']
        if name == 'stale':
            items[0]['grant'] = 'previous-episode'
        if name in ('one_tick_late', 'one_tick_early'):
            items[0]['tick'] += 1 if name == 'one_tick_late' else -1
        if name == 'cut':
            data['coverage'][0].update(through=3, issued=['left-0', 'left-2'])
            del items[1:3]
        report = grade(plan, data, original['plan'])
        unkeyed = 0
        for ep, row in zip(plan['episodes'], data['coverage'], strict=True):
            ticks = [v['tick'] for v in items if v['episode'] == row['episode']]
            due = [g['due'] for g in ep['grants'] if g['grant'] in row['issued']]
            unkeyed += tick_coverage(due, ticks, ep['budget'], row['through'])['exactly_once']
        panels[name] = dict(ticks_only_exact=unkeyed, keyed=report)
    return panels


def card():
    return dict(schema='rua-handback-evidence-v1', observed={s: recount(s) for s in RECEIPTS},
                synthetic=controls(), new_policy_calls=0, task_score=None)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--example', action='store_true', help='emit synthetic plan and ledger instead of a report')
    args = parser.parse_args()
    if args.example:
        schedule, ledger = fixture()
        print(json.dumps(dict(plan=schedule, ledger=ledger), sort_keys=True, indent=2))
    else:
        result = card()
        need(pin(result) == pin(read(HERE / 'card.json')), 'reference drift')
        print(json.dumps(result, sort_keys=True, indent=2))
