"""Paired audit of the opportunity to check 20 further ticks. No simulator or policy dependencies."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

SCHEMA = 'rua-paired-followup-v1'
SIDES = ('left','right')
CATEGORIES = ('never','late','failed','passed')
FIELDS = ('horizon','strict','strict_first','followed','strict20','any_later_strict_loss','endpoint_strict_loss')


def need(value, reason):
    if not value:
        raise ValueError(reason)


def unique(pairs):
    obj = dict(pairs)
    need(len(obj)==len(pairs), 'duplicate JSON key')
    return obj


def read(path):
    return json.loads(path.read_bytes(),object_pairs_hook=unique)


def digest(data):
    raw = json.dumps(data,allow_nan=False,sort_keys=True,separators=(',',':')).encode()
    return hashlib.sha256(raw).hexdigest()


def valid(k):
    return type(k) is str and re.fullmatch('[a-f0-9]{64}',k) and k!='0'*64


def freeze(plan):
    need(type(plan) is dict and set(plan)=={'schema','ticks','hz','judge','left','right','pairs'} and
         plan['schema']==SCHEMA and type(plan['ticks']) is int and plan['ticks']>=10 and
         type(plan['hz']) is int and plan['hz']>0 and valid(plan['judge']), 'unknown clock, judge or schema')
    need(all(valid(plan[k]) for k in SIDES) and plan['left']!=plan['right'], 'two different execution profiles required')
    pairs = plan['pairs']
    need(type(pairs) is list and pairs, 'empty panel')
    seen,tickets = set(),set()
    for pair in pairs:
        need(type(pair) is dict and set(pair)=={'start','request','left','right'} and all(map(valid,pair.values())),
             'each pair needs one start, one request and two tickets')
        seen.add((pair['start'],pair['request']))
        tickets.update(pair[k] for k in SIDES)
    need(len(seen)==len(pairs) and len(tickets)==2*len(pairs), 'duplicate request at start or reused ticket')
    return digest(plan)


def classify(t, ticks):
    need(type(t) is dict and set(t)==set(FIELDS) and type(t['horizon']) is int and t['horizon']==ticks and
         type(t['strict']) is bool and type(t['followed']) is bool, 'incomplete or inconsistent terminal')
    first,gap,end = t['strict_first'],t['any_later_strict_loss'],t['strict']
    if first is None:
        need(not end and not t['followed'] and gap is t['strict20'] is t['endpoint_strict_loss'] is None,
             'no first placement, no follow-up verdict')
        return 'never'
    need(type(first) is int and 10<=first<=ticks and type(gap) is bool and t['endpoint_strict_loss'] is (not end),
         'invalid first placement or endpoint loss')
    remaining = ticks-first
    need(t['followed'] is (remaining>=20) and (gap or end) and
         (not gap or remaining>0 and (not end or remaining>10)), 'contradictory follow-up or lost ticks')
    if remaining<20:
        need(t['strict20'] is None,'an incomplete window must be null')
        return 'late'
    need(type(t['strict20']) is bool and (t['strict20'] or gap) and
         (not (t['strict20'] and gap) or remaining>20 and (not end or remaining>30)), 'invalid 20-tick verdict')
    return 'passed' if t['strict20'] else 'failed'


def margin(values):
    return dict(n=len(values),histogram=dict(Counter(str(v) for v in values)),
                minimum=min(values,default=None),maximum=max(values,default=None))


def summarize(rows,ticks):
    states = [classify(t,ticks) for t in rows]
    counts = {k:states.count(k) for k in CATEGORIES}
    late_loss = sum(s=='late' and t['any_later_strict_loss'] for s,t in zip(states,rows,strict=True))
    ever = len(rows)-counts['never']
    observed = counts['passed']+counts['failed']
    bounds = None if not ever else dict(lower=counts['passed'],upper=counts['passed']+counts['late']-late_loss,
                                      denominator=ever)
    return dict(categories=counts,strict=sum(t['strict'] for t in rows),ever_strict=ever,
                followed=observed,strict20_given_followed=None if not observed else dict(n=counts['passed'],d=observed),
                late_with_observed_loss=late_loss,hold_bounds_given_reached=bounds,
                lost_at_end_after_pass=sum(t['strict20'] is True and not t['strict'] for t in rows),
                spare_ticks=margin([ticks-20-t['strict_first'] for t in rows if t['strict_first'] is not None]))


def paired(bits):
    cells = Counter(bits)
    return dict(n=len(bits),both=cells[True,True],left_only=cells[True,False],right_only=cells[False,True],
                neither=cells[False,False])


def compare(pairs,ticks):
    need(pairs,'no pairs')
    left,right = zip(*pairs,strict=True)
    a,b = [summarize(rows,ticks) for rows in (left,right)]
    table = Counter((classify(x,ticks),classify(y,ticks)) for x,y in pairs)
    joint = {i:{j:table[i,j] for j in CATEGORIES} for i in CATEGORIES}
    followed = [(x['strict20'],y['strict20']) for x,y in pairs if x['followed'] and y['followed']]
    common = [(x,y) for x,y in pairs if x['strict'] and y['strict']]
    def delta(src):
        return margin([y['strict_first']-x['strict_first'] for x,y in src
                       if x['strict_first'] is not None and y['strict_first'] is not None])
    return dict(requests=len(pairs),left=a,right=b,joint=joint,
                terminal=paired([(x['strict'],y['strict']) for x,y in pairs]),
                first_tick_right_minus_left=delta(pairs),both_terminal_first_delta=delta(common),
                opportunity_given_both_terminal=paired([(x['followed'],y['followed']) for x,y in common]),
                common_followed=len(followed),paired_strict20=paired(followed) if followed else None)


def audit(plan,pin,records,*,after_pass=False):
    need(freeze(plan)==pin and type(records) is list and len(records)==2*len(plan['pairs']), 'plan or coverage mismatch')
    by_ticket,replays = {},{}
    for row in records:
        need(type(row) is dict and set(row)=={'ticket','terminal','replay','binding'} and
             valid(row['ticket']) and row['ticket'] not in by_ticket and valid(row['replay']) and
             row['binding']==digest([pin,row['ticket'],row['replay'],row['terminal']]), 'duplicate or unbound receipt')
        by_ticket[row['ticket']] = row['terminal']
        replays[row['ticket']] = row['replay']
    need(set(by_ticket)=={p[k] for p in plan['pairs'] for k in SIDES},'incomplete or foreign response')
    pairs = [tuple(by_ticket[p[k]] for k in SIDES) for p in plan['pairs']]
    for keys,(left,right) in zip(plan['pairs'],pairs,strict=True):
        need(replays[keys['left']]!=replays[keys['right']] or digest(left)==digest(right),
             'conflicting terminal for identical replay on the same request')
    report = dict(plan=pin,ticks=plan['ticks'],hz=plan['hz'],starts=len({p['start'] for p in plan['pairs']}),
                last_followable_tick=plan['ticks']-20 if plan['ticks']>=30 else None,**compare(pairs,plan['ticks']))
    if after_pass:
        ends = [(x['strict'],y['strict']) for x,y in pairs if x['strict20'] is True and y['strict20'] is True]
        report['terminal_given_both_passed'] = paired(ends) if ends else None
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='mode',required=True)
    for op in ('freeze','score'):
        parser = sub.add_parser(op)
        parser.add_argument('plan',type=Path)
        if op=='score':
            parser.add_argument('receipts',type=Path)
            parser.add_argument('--pin',required=True)
            parser.add_argument('--after-pass',action='store_true',
                                help='also report endpoints on requests where both held for 20 ticks')
    args = ap.parse_args()
    try:
        plan = read(args.plan)
        if args.mode=='freeze':
            print(freeze(plan))
        else:
            print(json.dumps(audit(plan,args.pin,read(args.receipts),after_pass=args.after_pass),indent=2,sort_keys=True))
    except (OSError,ValueError,TypeError) as error:
        ap.error(str(error))


if __name__=='__main__':
    main()
