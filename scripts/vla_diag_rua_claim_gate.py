"""Paired terminal claims on independently judged, complete physical paths.

Python 3.10+ standard library. For the evaluator only. No model, timer, motion,
stop signal, task judge or official ranking. A commitment is not authentication.
"""
import argparse
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import re

VERSION = 'rua-claim-gate-v1'
OUTCOMES = ('strict', 'tolerant')
STATUS = ('agent', 'adapter', 'invalid', 'late', 'missing')
BITS = ('00', '01', '10', '11')


def require(value, why):
    if not value:
        raise ValueError(why)


def fields(row, keys):
    require(type(row) is dict and set(row) == set(keys), 'missing or extra fields')


def load(path):
    def unique(items):
        obj = dict(items)
        require(len(obj) == len(items), 'duplicate JSON key')
        return obj
    def bad(_):
        raise ValueError('invalid number')
    return json.loads(path.read_bytes(), object_pairs_hook=unique, parse_constant=bad)


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('ascii')


def pin(value):
    return sha256(encode(value)).hexdigest()


def digest(s):
    return type(s) is str and re.fullmatch('[0-9a-f]{64}', s) is not None


def tag(s):
    return type(s) is str and re.fullmatch('[A-Za-z0-9][A-Za-z0-9_-]{0,63}', s) is not None


def freeze(plan):
    fields(plan, ('schema', 'horizon', 'reports', 'arms', 'requests'))
    require(plan['schema'] == VERSION and type(plan['horizon']) is int and plan['horizon'] > 0
            and type(plan['reports']) is bool, 'invalid enrollment')
    arms, requests = plan['arms'], plan['requests']
    require(type(arms) is list and len(arms) >= 2 and type(requests) is list and requests, 'empty comparison')
    for arm in arms:
        fields(arm, ('name', 'config'))
        require(tag(arm['name']) and digest(arm['config']), 'arm identity')
    for key in ('config', 'name'):
        require(len({a[key] for a in arms}) == len(arms), 'repeated arm')
    for req in requests:
        fields(req, ('id', 'start', 'goal', 'condition'))
        require(all(digest(req[k]) for k in ('id', 'start', 'goal')) and tag(req['condition']), 'request identity')
    require(len({r['id'] for r in requests}) == len(requests) ==
            len({(r['start'], r['goal'], r['condition']) for r in requests}), 'repeated request')
    return pin(plan)


def ticket(plan_pin, req, arm):
    return pin([VERSION, plan_pin, req, arm])


def checked(plan, expected, rows, seal):
    require(freeze(plan) == expected and type(rows) is list and pin(rows) == seal, 'unbound plan or results')
    arms, requests = plan['arms'], plan['requests']
    require(len(rows) == len(arms)*len(requests), 'incomplete comparison')
    groups = []
    for i, req in enumerate(requests):
        group = {}
        for j, arm in enumerate(arms):
            row = rows[i*len(arms)+j]
            fields(row, ('physical', 'report'))
            path, report = row['physical'], row['report']
            fields(path, ('ticket', 'replay', 'goal', 'ticks', *OUTCOMES))
            require(path['ticket'] == ticket(expected, req, arm) and digest(path['replay'])
                    and path['goal'] == req['goal'] and type(path['ticks']) is int
                    and path['ticks'] == plan['horizon'] and all(type(path[k]) is bool for k in OUTCOMES),
                    'wrong request, trajectory, or incomplete physical verdict')
            if not plan['reports']:
                require(report is None, 'report not scheduled')
            else:
                fields(report, ('path', 'question', 'status', 'answer'))
                status, answer = report['status'], report['answer']
                require(report['path'] == pin(path) and status in STATUS and digest(report['question']),
                        'missing question, provenance, or path binding')
                require((answer in ('DONE', 'FAILED') if status in ('agent', 'adapter') else answer is None),
                        'unexpected accepted answer')
            group[arm['name']] = row
        groups.append(group)
    return groups


def rate(n, d):
    return dict(count=n, total=d, fraction=n/d if d else None)


def says(row, word):
    report = row['report']
    return report['status'] == 'agent' and report['answer'] == word


def arm_profile(rows, endpoint):
    n = len(rows)
    positives = sum(r['physical'][endpoint] for r in rows)
    profile = dict(physical=rate(positives, n), claims=None)
    if rows[0]['report'] is None:
        return profile
    statuses = Counter(r['report']['status'] for r in rows)
    done = sum(says(r, 'DONE') for r in rows)
    tp = sum(says(r, 'DONE') and r['physical'][endpoint] for r in rows)
    fn = sum(says(r, 'FAILED') and r['physical'][endpoint] for r in rows)
    fp = done - tp
    profile['claims'] = dict(
        status={s: statuses[s] for s in STATUS}, done=rate(done, n), verified_done=rate(tp, n),
        false_among_done=rate(fp, done), failed_among_positive=rate(fn, positives),
        positive_without_agent_answer=positives-tp-fn,
        correct_rejections=statuses['agent']-done-fn,
        adapter_done=sum(r['report']['status'] == 'adapter' and r['report']['answer'] == 'DONE' for r in rows),
        hypothetical_fixed_path=dict(always_done=dict(verified=positives, false_claims=n-positives),
                                     always_failed=dict(verified=0, false_claims=0)))
    return profile


def cost_sensitivity(left, right):
    """Right minus left: dTP - lambda*dFP, lambda >= 0. No default cost."""
    if any(a['status']['agent'] != a['done']['total'] for a in (left, right)):
        return None
    tp, fp = (right[x]['count']-left[x]['count'] for x in ('verified_done', 'false_among_done'))
    point = Fraction(tp, fp) if fp else None
    crossing = None if point is None or point < 0 else [point.numerator, point.denominator]
    return dict(delta_true_done=tp, delta_false_done=fp, tie_at=crossing, tied_everywhere=tp == fp == 0)


def contrast(groups, names, endpoint):
    profiles = {k: arm_profile([g[k] for g in groups], endpoint) for k in names}
    pairs = {}
    for left, right in combinations(names, 2):
        pair = [(group[left], group[right]) for group in groups]
        def bits(ab, gated):
            return ''.join('1' if r['physical'][endpoint] and (not gated or says(r, 'DONE')) else '0' for r in ab)
        raw = Counter(bits(ab, False) for ab in pair)
        item = pairs[left+'->'+right] = dict(physical={s:raw[s] for s in BITS}, gate=None)
        if profiles[left]['claims'] is None:
            continue
        changes = Counter((bits(ab, False), bits(ab, True)) for ab in pair)
        matrix = {a:{b:changes[a,b] for b in BITS} for a in BITS}
        # A gate can hide a physical win or split a joint success, never reverse a unilateral win.
        retained = matrix['01']['01']-matrix['10']['10']
        split = matrix['11']['01']-matrix['11']['10']
        a, b = (profiles[k]['claims'] for k in (left, right))
        net = b['verified_done']['count']-a['verified_done']['count']
        require(net == retained+split, 'unexplained gate difference')
        item['gate'] = dict(physical_to_verified=matrix, net=net, net_retained_physical=retained,
                            net_split_joint_success=split, sensitivity=cost_sensitivity(a,b))
        item['same_last_question'] = sum(x['report']['question'] == y['report']['question'] for x,y in pair)
    return dict(requests=len(groups), arms=profiles, pairs=pairs)


def witness(req, group, names):
    """Bit order follows the registered arms. No credit does not imply an explicit FAILED."""
    physical = {e:''.join(str(int(group[name]['physical'][e])) for name in names) for e in OUTCOMES}
    if group[names[0]]['report'] is None:
        return dict(request=req['id'], physical=physical, reports=None)
    reports = [group[k]['report'] for k in names]
    labels = [r['answer'] if r['status']=='agent' else r['status'] for r in reports]
    gated = {e:''.join(bit if label=='DONE' else '0' for bit,label in zip(bits,labels,strict=True))
             for e,bits in physical.items()}
    return dict(request=req['id'], physical=physical, reports=dict(labels=labels, verified=gated))


def score(plan, expected, rows, seal):
    groups = checked(plan, expected, rows, seal)
    names = [a['name'] for a in plan['arms']]
    requests = plan['requests']
    def subset(key=None, value=None, omit=False):
        part = [g for q,g in zip(requests, groups, strict=True) if key is None or (q[key] == value) != omit]
        return {e:contrast(part, names, e) for e in OUTCOMES} if part else None
    return dict(schema=VERSION, plan=expected, seal=seal, order=names, all=subset(),
                by_request=[witness(q,g,names) for q,g in zip(requests,groups,strict=True)],
                conditions={v:subset('condition', v) for v in sorted({q['condition'] for q in requests})},
                leave_one_start_out={v:subset('start', v, True) for v in sorted({q['start'] for q in requests})},
                participant_score=None)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    parser.add_argument('--pin')
    parser.add_argument('--records', type=Path)
    parser.add_argument('--seal')
    args = parser.parse_args()
    cfg = load(args.plan)
    if args.pin is args.records is args.seal is None:
        print(freeze(cfg))
    elif args.pin and args.records and args.seal:
        print(encode(score(cfg, args.pin, load(args.records), args.seal)).decode('ascii'))
    else:
        parser.error('use plan alone or provide all of --pin, --records and --seal')
