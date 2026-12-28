"""Score HOLD, SAME and SWITCH at identical hand-backs. Python 3.10+, no dependencies.

Inputs come from an independent evaluator. IDs and terminal evidence are validated here;
the utility cannot attest the simulation, private observations or the worker itself.
"""
import argparse
from collections import Counter
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
from random import Random

VERSION = 'rua-crossover-value-v1'
POLICIES = ('a','b')
ARMS = ('hold',*POLICIES)
RELATIVE = ('hold','same','switch')
METRICS = ('strict','supported')


def need(ok,why):
    if not ok:
        raise ValueError(why)


def digest(doc):
    return sha256(json.dumps(doc,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def valid(h):
    return type(h) is str and len(h)==64 and all(c in '0123456789abcdef' for c in h)


def unique(items):
    need(len(items)==len(dict(items)),'duplicate JSON field')
    return dict(items)


def read(path):
    return json.loads(path.read_bytes(),object_pairs_hook=unique)


def register(plan):
    need(type(plan) is dict and set(plan)=={'schema','policies','anchors'} and plan['schema']==VERSION and
         type(plan['anchors']) is list and plan['anchors'] and type(plan['policies']) is dict and
         set(plan['policies'])==set(POLICIES),'missing crossover plan')
    skills = plan['policies']
    for p in skills.values():
        need(type(p) is dict and set(p)=={'profile','chunk'} and valid(p['profile']) and
             type(p['chunk']) is int and 1<=p['chunk']<=20,'invalid skill profile')
    need(skills['a']['profile']!=skills['b']['profile'],'identical retry policies')
    keys,parents,histories = {},set(),set()
    for a in plan['anchors']:
        need(type(a) is dict and set(a)=={'parent','source','prefix','first_input',*ARMS} and
             valid(a['parent']) and valid(a['first_input']) and a['parent'] not in parents and
             a['source'] in POLICIES and type(a['prefix']) is dict and set(a['prefix'])=={'commands','states','end'}
             and all(map(valid,a['prefix'].values())),'invalid or repeated return')
        parents.add(a['parent'])
        k = digest(a['prefix'])
        need(k not in histories,'repeated physical history')
        histories.add(k)
        for arm in ARMS:
            need(valid(a[arm]) and a[arm] not in keys,'repeated or invalid ticket')
            keys[a[arm]] = a,arm
    need(parents.isdisjoint(keys),'cannot reuse a prefix ticket')
    return digest(plan),keys


def results(plan,pin,rows):
    marker,keys = register(plan)
    need(pin==marker and type(rows) is list and len(rows)==len(keys),'wrong registration or partial panel')
    out = {a['parent']:dict(source=a['source']) for a in plan['anchors']}
    seen = set(out)
    for r in rows:
        need(type(r) is dict and set(r)=={'key','parent','arm','motion','prefix','window','contact','skill',
             'first_input','calls','tick','horizon','hz'} and valid(r['key']) and r['key'] in keys,'unknown branch')
        a,arm = keys[r['key']]
        item = out[a['parent']]
        need(r['parent']==a['parent'] and r['arm']==arm and r['prefix']==a['prefix'] and arm not in item and
             valid(r['motion']) and r['motion'] not in seen,'changed history or reused record')
        seen.add(r['motion'])
        skill = plan['policies'].get(arm)
        calls = 0 if not skill else 1+279//skill['chunk']
        clock = (r['tick'],r['hz'],r['horizon'],r['calls'])
        need(all(type(x) is int for x in clock) and clock==(280,20,560,calls) and
             r['skill']==(skill['profile'] if skill else None) and
             r['first_input']==(a['first_input'] if skill else None),'unmatched policy, first input or clock')
        w = r['window']
        need(type(w) is str and len(w)==10 and set(w)<=set('0123') and type(r['contact']) is bool,
             'incomplete placement or release window')
        ok = set(w)<=set('13') and not r['contact']
        item[arm] = dict(strict=ok,supported=ok and w=='3'*10,calls=calls)
    return out


def resolve(item,word):
    if word in ARMS:
        return word
    need(word in RELATIVE,'invalid action')
    same = item['source']
    return same if word=='same' else ('b' if same=='a' else 'a')


def allocation(total,counts,n):
    # Expected successes after a uniform permutation of the same concrete actions.
    mean = Fraction(sum(total[a]*counts[a] for a in ARMS),n)
    return dict(numerator=mean.numerator,denominator=mean.denominator)


def score(out,choices=None):
    need(out and all(set(v)=={'source',*ARMS} and v['source'] in POLICIES for v in out.values()),'partial panel')
    if choices is not None:
        need(type(choices) is dict and choices.keys()==out.keys() and all(c in RELATIVE for c in choices.values()),
             'missing or illegal relative choice')
    rules = {k:dict.fromkeys(out,k) for k in (*ARMS,'same','switch')}
    if choices is not None:
        rules['selected'] = choices
    n = len(out)
    report = dict(returns=n)
    for metric in METRICS:
        counts = Counter()
        total = {a:sum(r[a][metric] for r in out.values()) for a in ARMS}
        for r in out.values():
            counts[''.join('1' if r[resolve(r,a)][metric] else '0' for a in RELATIVE)] += 1
        cells = {f'{i:03b}':counts[f'{i:03b}'] for i in range(8)}
        policies = {}
        for name,rule in rules.items():
            arms = Counter()
            wins = gains = losses = calls = 0
            for k,r in out.items():
                arm = resolve(r,rule[k])
                arms[arm] += 1
                h,w = r['hold'][metric],r[arm][metric]
                wins += w
                gains += w and not h
                losses += h and not w
                calls += r[arm]['calls']
            policies[name] = dict(successes=wins,gains=gains,losses=losses,skill_calls=calls,
                                  on_disagreements=wins-cells['111'],allocation={a:arms[a] for a in ARMS},
                                  same_allocation_uniform=allocation(total,arms,n))
        report[metric] = dict(hold_same_switch=cells,disagreements=n-cells['111']-cells['000'],
                              oracle=n-cells['000'],policies=policies)
    return report


def register_starts(plan,starts):
    """Bind pairs before scoring. One physical start, one goal, two distinct source histories."""
    plan_pin,_ = register(plan)
    parents = {x['parent']:x['source'] for x in plan['anchors']}
    need(type(starts) is list and 2*len(starts)==len(parents),'expected two returns per start')
    seen,assignments = set(),set()
    for unit in starts:
        need(type(unit) is dict and set(unit)=={'start','request',*POLICIES} and all(map(valid,unit.values())) and
             unit['start'] not in seen and unit['request'] not in assignments,'repeated start or request')
        seen.add(unit['start'])
        assignments.add(unit['request'])
        for controller in POLICIES:
            need(parents.pop(unit[controller],None)==controller,'repeated, missing or misassigned history')
    need(not parents,'unpaired histories')
    return digest(dict(schema='rua-crossover-paired-starts-v1',plan=plan_pin,starts=starts))


def paired_contrast(values):
    """Difference in successes per pair. Both outcomes in a pair share the same bootstrap weight."""
    n = len(values)
    need(n>0 and all(type(x) is int and -2<=x<=2 for x in values),'invalid within-start contrasts')
    counts = Counter(values)
    interval = None
    if n>1:
        rng = Random(202)
        # Nearest-rank 2.5% and 97.5% of 10,000 resamples. Sort values for input-order invariance.
        data = sorted(values)
        draws = sorted(sum(rng.choices(data,k=n)) for _ in range(10000))
        interval = [100*draws[k]/(2*n) for k in (249,9749)]
    return dict(starts=n,returns=2*n,delta_successes=sum(values),switch_minus_same_pp=100*sum(values)/(2*n),
                starts_by_delta={str(k):counts[k] for k in range(-2,3)},interval95_pp=interval,
                bootstrap=dict(unit='start',draws=10000 if n>1 else 0,seed=202,percentile='nearest_rank'))


def paired_score(plan,pin,starts,rows,choices=None):
    need(register_starts(plan,starts)==pin,'changed start assignments or plan')
    out = results(plan,digest(plan),rows)
    report = score(out,choices)
    for metric in METRICS:
        policies = report[metric]['policies']
        a,b = policies['same'],policies['switch']
        expected = dict(hold=0,a=len(starts),b=len(starts))
        need(a['allocation']==b['allocation']==expected and a['skill_calls']==b['skill_calls'],
             'controller counts or total calls not matched')
        diffs = []
        for unit in starts:
            pair = [out[unit[c]] for c in POLICIES]
            diffs.append(sum(r[resolve(r,'switch')][metric]-r[resolve(r,'same')][metric] for r in pair))
        need(sum(diffs)==b['successes']-a['successes'],'inconsistent comparison')
        report[metric]['paired'] = paired_contrast(diffs)
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(required=True,dest='mode')
    for cmd in ('freeze','score'):
        s = sub.add_parser(cmd)
        s.add_argument('directory',type=Path)
        s.add_argument('--starts',type=Path,help='precommitted pairs, one request per distinct start')
        if cmd=='score':
            s.add_argument('--pin',required=True)
            s.add_argument('--choices',type=Path)
    args = ap.parse_args()
    plan = read(args.directory/'plan.json')
    starts = read(args.starts) if args.starts else None
    if args.mode=='freeze':
        print(register_starts(plan,starts) if args.starts else register(plan)[0])
        return
    rows = read(args.directory/'branches.json')
    choices = read(args.choices) if args.choices else None
    need(not args.choices or type(choices) is dict,'expected a decision map')
    report = (paired_score(plan,args.pin,starts,rows,choices) if args.starts else
              score(results(plan,args.pin,rows),choices))
    print(json.dumps(report,indent=2,sort_keys=True))


if __name__=='__main__':
    main()
