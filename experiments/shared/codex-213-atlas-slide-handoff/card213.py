"""Frozen schedule and simulator-free recount of the slide transport control."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'codex-031-atlas'))
from bank_audit import encode, need, sha
import vla_diag_atlas_slide as slide

ARMS = (-1, 0, 1, 2, 3)  # one shared idle control, four actions
RULE = 'closed-side-push-dsd-130-150-v1'


def save(path, doc):
    with path.open('xb') as f:
        f.write(encode(doc)+b'\n')


def read(path, pin=None):
    raw = path.read_bytes()
    raw = gzip.decompress(raw) if path.suffix == '.gz' else raw.replace(b'\r\n', b'\n')
    value = json.loads(raw)
    need(raw == encode(value)+b'\n' and (pin is None or pin == sha(raw)), 'changed receipt')
    return value


def job(i, arm):
    need(type(arm) is int and arm in ARMS, 'unknown control')
    meta, text = slide.generate(i, max(arm, 0))
    fields = [RULE, meta['request'], 'stationary' if arm < 0 else 'push']
    return dict(meta, arm=arm, key=sha(encode(fields))), text


def schedule():
    groups = [[job(i, a)[0] for a in ARMS] for i in range(len(slide.STARTS))]
    need(len(groups) == len({g[0]['graph'] for g in groups}) == 24 and
         len({j['key'] for g in groups for j in g}) == 120 and
         len({j['request'] for g in groups for j in g}) == 96 and
         len({tuple(j['semantic']) for g in groups for j in g}) == 8, 'duplicate design')
    return dict(rule=RULE, version=slide.VERSION, hz=20, reset=30, horizon=slide.TICKS,
                wall_ns=slide.WALL_NS, grant=[131, 150], pilot=0, groups=groups)


def locked():
    doc = schedule()
    need(encode(read(HERE/'plan.json')) == encode(doc), 'changed plan')
    return sha(encode(doc))


def digest(s):
    need(type(s) is str and re.fullmatch('[0-9a-f]{64}', s), 'bad digest')
    return s


def screen(start):
    need(set(start) == {'reset', 'surface', 'shift_um', 'angle_mdeg', 'contact', 'initial_zone'}, 'screen fields')
    digest(start['reset'])
    need(all(type(start[k]) is bool for k in ('surface', 'contact', 'initial_zone')) and
         all(type(start[k]) is int and start[k] >= 0 for k in ('shift_um', 'angle_mdeg')), 'screen values')
    return (start['surface'] and not start['contact'] and not start['initial_zone'] and
            start['shift_um'] <= 5000 and start['angle_mdeg'] <= 5000)


def check_arm(i, arm, start, r):
    j, _ = job(i, arm)
    need(set(r) == {'key', 'motion', 'replayed', 'direct_ns', 'hybrid_ns', 'grant', 'stale_rejected'}
         and r['key'] == j['key'] and r['stale_rejected'] is True, 'wrong ticket or handback')
    m = r['motion']
    need(set(m) == {'reset', 'states', 'commands', 'signals', 'sim_us'} and m['reset'] == start['reset'] and
         digest(m['states']) and digest(m['commands']) and type(m['sim_us']) is int and m['sim_us'] == 14000000
         and sha(encode(m)) == r['replayed'], 'replay or simulation clock mismatch')
    expected = dict(start=130, limit=150, end=150, remaining=130, reason='completed', returned=True,
                    physical_can_act=True)
    need(encode(r['grant']) == encode(expected) and all(type(r[k]) is int and 0 < r[k] < slide.WALL_NS
         for k in ('direct_ns', 'hybrid_ns')), 'wrong grant or wall budget')
    if arm < 0:
        for goal in range(4):
            x = slide.score(m['signals'], goal)
            need(not x['nominal20'] and x['first_zone'] is None and x['first_contact'] is None
                 and not x['terminal'] and not x['tolerant'], 'idle false positive')
        return None
    return slide.score(m['signals'], arm)


def group(i, doc, plan):
    need(set(doc) == {'plan', 'index', 'screen', 'arms'} and type(doc['index']) is int and
         doc['index'] == i and doc['plan'] == plan, 'wrong group')
    eligible = screen(doc['screen'])
    need(type(doc['arms']) is list and len(doc['arms']) == (5 if eligible else 0), 'missing controls')
    results = [check_arm(i, a, doc['screen'], r) for a, r in zip(ARMS, doc['arms'])]
    return results[1:]


def totals(results):
    return {k: sum(bool(x[k]) for x in results) for k in ('nominal20', 'terminal', 'first_contact', 'pushed', 'first_zone',
            'zone_lost', 'window_lost', 'contact_at_return', 'contact_across_return', 'tolerant', 'strict',
            'pinch3', 'off_surface3', 'other_contact_ticks')}


def report(docs, pilot):
    plan = locked()
    need(len(docs) == (1 if pilot else len(slide.STARTS)), 'incomplete panel')
    by_room, by_target, rows = {}, {}, []
    starts, pairs, complete, grants = [], [], [], 0
    for i, d in enumerate(docs):
        records = group(i, d, plan)
        if not records:
            continue
        starts.append(i)
        grants += len(d['arms'])
        room, items = slide.STARTS[i]
        for j in range(2):
            if all(x['strict'] for x in records[2*j:2*j+2]):
                pairs.append([i, j])
        if all(x['strict'] for x in records):
            complete.append(i)
        for a, x in enumerate(records):
            name = items[a//2]+(' away' if a % 2 == 0 else ' toward')
            by_target.setdefault(name, []).append(x)
            by_room.setdefault(room, []).append(x)
            rows.append(dict(index=i, arm=a, **x))
    def split(table):
        return {k: dict(n=len(v), **totals(v)) for k, v in table.items()}
    passed = any(i == 0 for i, j in pairs) and any(x['index'] == 0 and x['contact_at_return'] for x in rows)
    need(pilot or passed, 'missing pilot clearance')
    return dict(plan=plan, pilot_only=pilot, pilot_passed=passed, groups=len(docs), admitted=starts,
                branches=len(rows), idle=len(starts), grants_returned=grants, policy_calls=0, paired=pairs,
                four_way=complete, accepted_semantics=sum(any(x['strict'] for x in v) for v in by_target.values()),
                receipts=[sha(encode(d)) for d in docs], by_room=split(by_room), by_request=split(by_target),
                counts=totals(rows), scores=rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_mutually_exclusive_group()
    cmd.add_argument('--freeze', action='store_true')
    cmd.add_argument('--pilot', action='store_true')
    args = parser.parse_args()
    if args.freeze:
        save(HERE/'plan.json', schedule())
        print(locked())
    else:
        docs = [read(HERE/'pilot.json.gz')]
        if not args.pilot:
            docs.extend(read(HERE/'rest.json.gz'))
        result = report(docs, args.pilot)
        print('card', sha(encode(result)))
        print(json.dumps({k:v for k,v in result.items() if k not in ('receipts', 'scores')}, indent=2))
