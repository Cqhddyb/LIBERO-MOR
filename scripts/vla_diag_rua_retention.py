"""Measure two ordered skills on evaluator-owned event streams. No simulator or model imports."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

VERSION = 'rua-two-skill-retention-v1'
ORDERS = ('sentence','reverse')
CUT,END,WINDOW = 280,560,10


def require(ok,why):
    if not ok:
        raise ValueError(why)


def encode(data):
    return json.dumps(data,sort_keys=True,allow_nan=False,separators=(',',':')).encode()


def digest(data):
    return sha256(encode(data)).hexdigest()


def unique(pairs):
    require(len(dict(pairs))==len(pairs),'duplicate JSON field')
    return dict(pairs)


def read(path):
    return json.loads(path.read_bytes(),object_pairs_hook=unique)


def write(path,doc):
    with path.open('xb') as f:
        f.write(encode(doc)+b'\n')


def pin(value):
    return type(value) is str and re.fullmatch('[0-9a-f]{64}',value) is not None


def index(plan):
    require(type(plan) is dict and set(plan)=={'schema','cases'} and plan['schema']==VERSION and
            type(plan['cases']) is list and plan['cases'],'empty or invalid roster')
    expected,requests,seen = {},set(),set()
    for case in plan['cases']:
        require(type(case) is dict and set(case)=={'request','start','targets',*ORDERS} and
                all(pin(case[k]) for k in ('request','start',*ORDERS)) and type(case['targets']) is list and
                len(case['targets'])==2 and all(map(pin,case['targets'])) and len(set(case['targets']))==2,
                'invalid trial commitments')
        identity = (case['start'],*sorted(case['targets']))
        require(case['request'] not in requests and identity not in seen,'duplicate request at one start')
        requests.add(case['request'])
        seen.add(identity)
        for order in ORDERS:
            key = case[order]
            require(key not in expected,'reused arm')
            expected[key] = case,order
    return expected


def judge(case,order,row):
    require(type(row) is dict and set(row)=={'arm','start','motion','return_tick','horizon','events','end_contact'} and
            order in ORDERS and row['arm']==case[order] and row['start']==case['start'] and pin(row['motion']),
            'wrong trial, start or motion')
    require(type(row['return_tick']) is type(row['horizon']) is int and (row['return_tick'],row['horizon'])==(CUT,END)
            and type(row['end_contact']) is bool,'unconfirmed hand-back, horizon or monitored contact')
    events = row['events']
    require(type(events) is dict and set(events)==set(case['targets']) and all(type(x) is str and len(x)==END and
            set(x)<=set('01234567') for x in events.values()), 'need complete traces for both registered targets')
    first,second = (events[k] for k in case['targets'][::1 if order=='sentence' else -1])
    ending = first[-WINDOW:]+second[-WINDOW:]
    require(row['end_contact'] or not any(int(x)&4 for x in ending),'omitted finger contact on a target')
    local = '3'*WINDOW
    return dict(at_return=first[CUT-WINDOW:CUT]==local,first=first.endswith(local),second=second.endswith(local),
                strict=all(int(c)&1 for c in ending) and not row['end_contact'])


def matrix(values):
    table = dict(both=0,left_only=0,right_only=0,neither=0)
    for a,b in values:
        table['both' if a and b else 'left_only' if a else 'right_only' if b else 'neither'] += 1
    return table


def summary(rows):
    opportunities = [r for r in rows if r['at_return']]
    held = sum(r['first'] for r in opportunities)
    def endpoints(subset):
        return matrix((r['first'],r['second']) for r in subset)
    return dict(n=len(rows),strict=sum(r['strict'] for r in rows),at_return=len(opportunities),
                retained=held,lost=len(opportunities)-held,retention=held/len(opportunities) if opportunities else None,
                second_final=sum(r['second'] for r in rows),endpoints=endpoints(rows),
                endpoints_given_first=endpoints(opportunities))


def score(plan,expected_pin,rows):
    expected = index(plan)
    require(pin(expected_pin) and digest(plan)==expected_pin,'changed registered cases')
    require(type(rows) is list and len(rows)==len(expected),'incomplete or extra arms')
    results,receipts = {},set()
    for row in rows:
        require(type(row) is dict and pin(row.get('arm')) and row['arm'] in expected and row['arm'] not in results,
                'duplicate or unknown response')
        key = row['arm']
        results[key] = judge(*expected[key],row)
        require(row['motion'] not in receipts,'reused physical receipt')
        receipts.add(row['motion'])
    arms = {name:[results[c[name]] for c in plan['cases']] for name in ORDERS}
    by_case = matrix((a['strict'],b['strict']) for a,b in zip(*arms.values(),strict=True))
    arms['all'] = list(results.values())
    return dict(schema=VERSION,plan=expected_pin,submitted=digest(sorted(rows,key=lambda r:r['arm'])),
                cases=len(plan['cases']),starts=len({c['start'] for c in plan['cases']}),paired_strict=by_case,
                by_order={k:summary(v) for k,v in arms.items()},evidence='external_event_records_only')


def demo():
    ids = [digest('target A'),digest('target B')]
    case = dict(request=digest('joint'),start=digest('initial state and cameras'),targets=ids,
                **{k:digest(k) for k in ORDERS})
    rows = []
    for order in ORDERS:
        # Both arms finish the second target. The first is lost only in sentence order.
        first = '3'*CUT+('0' if order=='sentence' else '3')*CUT
        second = '0'*CUT+'3'*CUT
        events = dict(zip(ids if order=='sentence' else ids[::-1],(first,second),strict=True))
        rows.append(dict(arm=case[order],start=case['start'],motion=digest(['toy',order]),return_tick=CUT,
                         horizon=END,events=events,end_contact=False))
    return dict(schema=VERSION,cases=[case]),rows


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='mode',required=True)
    for name in ('demo','freeze','score'):
        cmd = sub.add_parser(name)
        cmd.add_argument('folder',type=Path)
        if name=='score':
            cmd.add_argument('--pin',required=True)
    args = ap.parse_args()
    f = args.folder
    if args.mode=='demo':
        f.mkdir(parents=True)
        plan,rows = demo()
        write(f/'plan.json',plan)
        write(f/'returns.json',rows)
    plan = read(f/'plan.json')
    index(plan)
    if args.mode=='score':
        print(json.dumps(score(plan,args.pin,read(f/'returns.json')),indent=2))
    else:
        print(digest(plan))


if __name__=='__main__':
    main()
