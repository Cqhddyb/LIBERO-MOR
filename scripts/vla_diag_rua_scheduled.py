"""Paired RUA audit on a frozen roster and *trusted, independently judged* live-clock receipts.

One service difference, full episodes, fixed horizon. Never impute a truncated
motion from the longer reference; never use an agent claim as a physical label.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re

if __package__:
    from .vla_diag_rua_timed import timed_report
else:
    from vla_diag_rua_timed import timed_report

SIDES = ('left', 'right')
VERSION = 'rua-scheduled-v1'


def need(ok, message):
    if not ok:
        raise ValueError(message)


def digest(doc):
    return sha256(json.dumps(doc, allow_nan=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def read(path):
    def unique(items):
        obj = dict(items)
        need(len(obj) == len(items), 'duplicate JSON field')
        return obj
    return json.loads(Path(path).read_bytes(), object_pairs_hook=unique)


def _pin(x):
    return type(x) is str and re.fullmatch('[0-9a-f]{64}', x) and x != '0'*64


def _fields(row, names):
    need(type(row) is dict and set(row) == set(names.split()), 'unexpected or missing fields')


def roster(plan):
    """Validate *before* issuing trials; keep the returned digest outside the evaluation host."""
    _fields(plan, 'version shared judge left right pairs horizon hz limit_ns cameras')
    need(plan['version'] == VERSION and all(_pin(plan[k]) for k in ('shared','judge',*SIDES))
         and plan['left'] != plan['right'], 'distinct service identities and a common protocol required')
    need(all(type(plan[k]) is int and plan[k] > 0 for k in ('horizon','hz','limit_ns','cameras')),
         'invalid budget or terminal camera count')
    need(type(plan['pairs']) is list and plan['pairs'], 'empty roster')
    keys, cases = set(), set()
    for row in plan['pairs']:
        _fields(row,'case first left right')
        need(all(_pin(row[k]) for k in ('case',*SIDES)) and row['first'] in SIDES, 'unbound trial or order')
        need(row['case'] not in cases and row['left'] != row['right'] and
             not keys.intersection((row['left'],row['right'])), 'duplicate case or trial key')
        cases.add(row['case'])
        keys.update((row['left'],row['right']))
    return digest(plan)


def _validate(row, plan, pair, side):
    _fields(row,'case service shared judge evidence cost control_ns direct_ticks grants returns')
    need(row['case'] == pair['case'] and row['service'] == plan[side] and row['shared'] == plan['shared']
         and row['judge'] == plan['judge'] and _pin(row['evidence']), 'trial is not bound to this comparison')
    cost = row['cost']
    _fields(cost,'key ticks wall_ns camera_ns call_ns strict final')
    need(cost['key'] == pair[side], 'wrong trial key')
    horizon, deadline = plan['horizon'],plan['limit_ns']
    f, wall, ticks, control = cost['final'], cost['wall_ns'], cost['ticks'], row['control_ns']
    if f is not None:
        _fields(f,'frame status choice elapsed_ns control_ns sensor_ns other_terminal_ns reply_interval_ns delivered wall_reached')
    timed_report([cost],horizon=horizon,hz=plan['hz'],limit_ns=deadline)
    need(all(type(row[k]) is int and row[k] >= 0 for k in ('direct_ticks','grants','returns')) and
         row['direct_ticks'] <= ticks and row['returns'] <= row['grants'] and
         (ticks == row['direct_ticks'] or row['grants'] > 0), 'invalid writer counts')
    if ticks < horizon:
        need(f is None and control is None and wall >= deadline, 'only a verified live cutoff may truncate')
        return
    need(type(control) is int and 0 < control <= wall, 'missing last physical acknowledgement')
    if f is None:
        need(control >= deadline, 'missing terminal record on timely motion')
        return
    need(type(f['frame']) is int and type(f['elapsed_ns']) is int and type(f['delivered']) is int and
         f['control_ns'] == control < deadline and type(f['status']) is str, 'inconsistent terminal boundary')
    if f['status'] == 'sensor_expired':
        need(f['delivered'] == 0 and f['reply_interval_ns'] == 0, 'partial sensor bundle')
    else:
        need(f['delivered'] == plan['cameras'] and wall-f['reply_interval_ns'] < deadline,
             'missing view or query window already closed')
    need(cost['camera_ns'] <= control+f['sensor_ns'] and cost['call_ns'] <= control+f['reply_interval_ns'] and
         max(0,cost['camera_ns']-f['sensor_ns'])+max(0,cost['call_ns']-f['reply_interval_ns']) <= control,
         'disjoint waits do not fit the control and terminal intervals')


def _result(row, limit):
    cost = row['cost']
    y, report = cost['strict'], cost['final']
    accepted = report is not None and report['status'] == 'received'
    strict_in_time = y is True and row['control_ns'] < limit
    if y is None:
        label = 'truncated'
    elif not accepted:
        label = 'success_unreported' if y else 'failure_unreported'
    elif report['choice'] == 'DONE':
        label = 'true_done' if y else 'false_done'
    else:
        label = 'missed_success' if y else 'true_failed'
    return dict(physical=y, complete=y is not None, strict_in_time=strict_in_time, accepted=accepted,
                verified_done=label == 'true_done', label=label)


def bounds(pairs):
    """Sharp marginal count bounds. A difference of rates is the net count divided by n."""
    fields = ('left','right','gained','lost','changed','net')
    lower, upper = [0]*6, [0]*6
    n = 0
    for a,b in pairs:
        need(all(v is None or type(v) is bool for v in (a,b)), 'expected boolean or unknown')
        values = []
        for x,y in product(*[(0,1) if v is None else (int(v),) for v in (a,b)]):
            values.append((x,y,int(x < y),int(x > y),int(x != y),y-x))
        for i, column in enumerate(zip(*values, strict=True)):
            lower[i] += min(column)
            upper[i] += max(column)
        n += 1
    need(n > 0,'empty roster')
    return dict(n=n, **{k:[lo,hi] for k,lo,hi in zip(fields,lower,upper,strict=True)})


def _paired(rows):
    need(rows,'no pairs')
    events = ('physical','complete','strict_in_time','accepted','verified_done')
    report = {field:bounds((a[field],b[field]) for a,b in rows) for field in events}
    common = [(a['physical'], b['physical']) for a,b in rows if a['complete'] and b['complete']]
    report['physical_common'] = bounds(common) if common else None
    report['transitions'] = dict(Counter(a['label']+'->'+b['label'] for a,b in rows))
    report['newly_accepted'] = dict(Counter(b['label'] for a,b in rows if b['accepted'] and not a['accepted']))
    report['no_longer_accepted'] = dict(Counter(a['label'] for a,b in rows if a['accepted'] and not b['accepted']))
    return report


def score(plan, ledger, *, plan_pin, ledger_pin):
    need(roster(plan) == plan_pin, 'plan commitment mismatch')
    _fields(ledger,'plan rows')
    need(ledger['plan'] == plan_pin and digest(ledger) == ledger_pin, 'receipt commitment mismatch')
    rows = ledger['rows']
    need(type(rows) is list and len(rows) == 2*len(plan['pairs']), 'incomplete ledger')
    used, arms, matched = set(), {s:[] for s in SIDES}, []
    for i,pair in enumerate(plan['pairs']):
        for j,side in enumerate(SIDES if pair['first']=='left' else reversed(SIDES)):
            row = rows[2*i+j]
            _validate(row,plan,pair,side)
            need(row['evidence'] not in used,'reused execution evidence')
            used.add(row['evidence'])
            arms[side].append(row)
        matched.append(tuple(_result(arms[s][-1],plan['limit_ns']) for s in SIDES))
    report = dict(version=VERSION, plan=plan_pin, ledger=ledger_pin, paired=_paired(matched), by_first={})
    for i,side in enumerate(SIDES):
        items = arms[side]
        clock = timed_report([row['cost'] for row in items], horizon=plan['horizon'],hz=plan['hz'],
                             limit_ns=plan['limit_ns'])
        report[side] = dict(clock=clock, labels=dict(Counter(row[i]['label'] for row in matched)),
                            direct_ticks=sum(row['direct_ticks'] for row in items),
                            grants=sum(row['grants'] for row in items), returns=sum(row['returns'] for row in items))
        group = [ab for pair,ab in zip(plan['pairs'],matched,strict=True) if pair['first']==side]
        report['by_first'][side] = _paired(group) if group else None
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan',type=Path)
    parser.add_argument('ledger',type=Path)
    parser.add_argument('--plan-pin',required=True)
    parser.add_argument('--ledger-pin',required=True)
    args = parser.parse_args()
    result = score(read(args.plan),read(args.ledger),plan_pin=args.plan_pin,ledger_pin=args.ledger_pin)
    print(json.dumps(result,sort_keys=True,indent=2,allow_nan=False))


if __name__ == '__main__':
    main()
