"""Standalone end-of-episode judge conformance for single-placement RUA hosts.

Python 3.10+. Evaluator only. This is neither a perception model nor a simulator.
The physical input must come from a separate host/replay check, not from an agent.
"""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path


ATOMS = ('ap','ar','bp','br')
FIELDS = ('strict','tolerant','supported')
VERSION = 'rua-placement-judge-v1'


def require(ok, why):
    if not ok:
        raise ValueError(why)


def encode(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=True, separators=(',', ':'), allow_nan=False).encode()


def pin(data):
    return sha256(encode(data)).hexdigest()


def load(path):
    def unique(pairs):
        result = dict(pairs)
        require(len(result)==len(pairs),'duplicate field')
        return result
    def invalid(_):
        raise ValueError('invalid number')
    return json.loads(path.read_bytes(),object_pairs_hook=unique,parse_constant=invalid)


def fields(obj, names):
    require(type(obj) is dict and set(obj)==set(names), 'incorrect fields')


def count(value, bound):
    return type(value) is int and 0 <= value <= bound


def physical(goal, horizon, ticks, end):
    """No report, agent action, previous request, model name or result in this API."""
    require(goal in ATOMS and type(horizon) is int and horizon>=10 and count(ticks,horizon), 'goal or ticks')
    if ticks < horizon:
        require(end is None, 'truncated execution cannot have a final window')
        return dict.fromkeys(FIELDS)
    fields(end,('windows','finger_ticks','other_union','others'))
    windows, fingers = end['windows'],end['finger_ticks']
    fields(windows,ATOMS)
    require(all(type(v) is str and len(v)==10 and set(v)<=set('0123') for v in windows.values()),
            'incomplete predicate/support window')
    fields(fingers,'abprx')
    require(all(count(v,10) for v in fingers.values()), 'invalid terminal finger count')
    union, by_body = end['other_union'],end['others']
    fields(by_body,set('abprx')-set(goal))
    require(count(union,horizon),'invalid robot contact union')
    total = 0
    minimal = union<=2
    for role,record in by_body.items():
        fields(record,('contact_ticks','max_mm','max_deg'))
        n = record['contact_ticks']
        require(count(n,union) and n>=fingers[role], 'impossible contact counts')
        total += n
        for key in ('max_mm','max_deg'):
            value = record[key]
            require(type(value) in (int,float) and 0<=value and math.isfinite(value), 'invalid peak')
            minimal = minimal and value <= 10+1e-9
    require(union<=total, 'union exceeds sum')
    window = windows[goal]
    maintained = all(code in '13' for code in window)
    return dict(strict=maintained and not any(fingers.values()),
                tolerant=maintained and fingers[goal[0]]==0 and minimal,
                supported=window=='3'*10)


def judge(case):
    fields(case,('initial','final','selected','report','horizon','ticks','end'))
    require(case['initial'] in ATOMS and case['selected'] in (*ATOMS,None)
            and case['report'] in ('DONE','FAILED',None), 'unknown context')
    return physical(case['final'],case['horizon'],case['ticks'],case['end'])


def ticket(key,case):
    return pin([VERSION,key,case])


def reference(batch, expected):
    fields(batch,('schema','cases'))
    require(batch['schema']==VERSION and pin(batch)==expected, 'different challenge')
    require(type(batch['cases']) is list and batch['cases'], 'empty challenge')
    results = []
    seen = set()
    for item in batch['cases']:
        fields(item,('key','case','ticket'))
        key = item['key']
        require(type(key) is str and key.strip() and key not in seen and item['ticket']==ticket(key,item['case']),
                'repeated or changed case')
        seen.add(key)
        results.append(dict(ticket=item['ticket'],**judge(item['case'])))
    return dict(challenge=expected,results=results)


def compare(batch, expected, answer):
    truth = reference(batch,expected)
    fields(answer,('challenge','results'))
    submitted = answer['results']
    require(answer['challenge']==expected and type(submitted) is list and len(submitted)==len(truth['results']),
            'wrong batch or missing cases')
    failures = []
    stats = {k:0 for k in FIELDS}
    for wanted,actual in zip(truth['results'],submitted,strict=True):
        fields(actual,('ticket',*FIELDS))
        require(wanted['ticket']==actual['ticket'], 'different order or ticket')
        wrong = []
        for k in FIELDS:
            require(type(actual[k]) is bool or actual[k] is None, 'use boolean or null, never numeric flags')
            if wanted[k] is not actual[k]:
                stats[k] += 1
                wrong.append(k)
        if wrong:
            failures.append(dict(ticket=actual['ticket'],fields=wrong))
    return dict(ok=not failures,cases=len(submitted),mismatch=stats,errors=failures)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('input',type=Path)
    ap.add_argument('--pin',required=True,help='digest committed by the evaluator, not the submission')
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument('--reference',type=Path,help='write expected format, never overwrite')
    group.add_argument('--check',type=Path,help='compare an independent judge output; exit 2 for mismatch')
    args = ap.parse_args()
    payload = load(args.input)
    if args.reference is not None:
        response = reference(payload,args.pin)
        with args.reference.open('xb') as out:
            out.write(encode(response)+b'\n')
    else:
        result = compare(payload,args.pin,load(args.check))
        print(encode(result).decode())
        if not result['ok']:
            raise SystemExit(2)
