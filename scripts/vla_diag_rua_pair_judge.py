"""Offline two-placement conformance, not a simulator or a policy evaluation."""
import argparse
import math
from pathlib import Path
import sys

if __package__:
    from . import vla_diag_rua_endpoint_check as base
else:
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import vla_diag_rua_endpoint_check as base

need,fields,pin,encode,read = base.require,base.fields,base.pin,base.encode,base.load
SCHEMA = 'rua-pair-judge-v1'
GOALS = ('ap-bp','ap-br','ar-bp','ar-br')
COLUMNS = ('strict','tolerant','synchronized')
TICKS = 560


def physical(goal,ticks,measurement):
    """Only current evaluator-owned requirements and observations cross this boundary."""
    need(goal in GOALS and base.count(ticks,TICKS),'invalid goal or tick count')
    if ticks<TICKS:
        need(measurement is None,'truncation with fabricated endpoint')
        return dict.fromkeys(COLUMNS)
    fields(measurement,('atoms','fingers','others','other_union'))
    atoms,fingers,others,union = (measurement[k] for k in ('atoms','fingers','others','other_union'))
    for series,keys in ((atoms,base.ATOMS),(fingers,'abprx')):
        fields(series,keys)
        need(all(type(s) is str and len(s)==TICKS and set(s)<=set('0123') for s in series.values()),
             'incomplete or invalid measurement stream')
    fields(others,set('abprx')-set(goal))
    need(base.count(union,TICKS),'invalid bystander union')
    low = union<=2
    total = 0
    for role,obj in others.items():
        fields(obj,('contact_ticks','max_mm','max_deg'))
        n = obj['contact_ticks']
        need(base.count(n,union) and n>=TICKS-fingers[role].count('0'),'impossible robot contact count')
        total += n
        for k in ('max_mm','max_deg'):
            v = obj[k]
            need(type(v) in (int,float) and 0<=v and math.isfinite(v) and (k!='max_deg' or v<=180),
                 'invalid peak motion')
            low = low and v<=10+1e-9
    need(union<=total and union>=sum(any(fingers[k][t]!='0' for k in others) for t in range(TICKS)),
         'impossible contact union')
    a,b = goal.split('-')
    native = all(set(atoms[k][-10:])<=set('13') for k in (a,b))
    free = all(fingers[k].endswith('0'*10) for k in 'ab')
    strict = native and all(s.endswith('0'*10) for s in fingers.values())
    local = free and all(atoms[k].endswith('3'*10) for k in (a,b))
    return dict(strict=strict,tolerant=native and free and low,synchronized=local)


def evaluate(row):
    fields(row,('goal','ticks','measurement'))
    return physical(**row)


def challenge(rows):
    return dict(schema=SCHEMA,cases=[dict(ticket=pin([SCHEMA,i,x]),case=x) for i,x in enumerate(rows)])


def reference(batch,expected):
    fields(batch,('schema','cases'))
    need(batch['schema']==SCHEMA and pin(batch)==expected,'different input batch')
    cases = batch['cases']
    need(type(cases) is list and cases,'empty input')
    results = []
    for i,item in enumerate(cases):
        fields(item,('ticket','case'))
        need(item['ticket']==pin([SCHEMA,i,item['case']]),'changed case or order')
        results.append(dict(ticket=item['ticket'],**evaluate(item['case'])))
    return dict(challenge=expected,results=results)


def compare(batch,expected,submission):
    ref = reference(batch,expected)
    fields(submission,('challenge','results'))
    rows = submission['results']
    need(submission['challenge']==expected and type(rows) is list and len(rows)==len(ref['results']),
         'wrong challenge or incomplete answer')
    counts = dict.fromkeys(COLUMNS,0)
    errors = []
    for truth,actual in zip(ref['results'],rows,strict=True):
        fields(actual,('ticket',*COLUMNS))
        need(truth['ticket']==actual['ticket'],'misrouted or repeated result')
        bad = []
        for k in COLUMNS:
            value = actual[k]
            need(type(value) is bool or value is None,'boolean or null required')
            if value is not truth[k]:
                bad.append(k)
                counts[k] += 1
        if bad:
            errors.append(dict(ticket=truth['ticket'],fields=bad))
    return dict(ok=not errors,cases=len(rows),mismatch=counts,errors=errors)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input',type=Path)
    parser.add_argument('--pin',required=True)
    parser.add_argument('--check',type=Path,required=True)
    args = parser.parse_args()
    report = compare(read(args.input),args.pin,read(args.check))
    print(encode(report).decode())
    if not report['ok']:
        raise SystemExit(2)
