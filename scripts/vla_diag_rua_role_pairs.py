"""Read-only, two-alternative RUA choice audit. Python 3.10+, standard library.

A plan is evaluator-only. It contains the gold mapping! Do not forward the plan,
file names or ledger order to the policy. A plan digest is not source authentication.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

VERSION = 'role-pair-v1'
MIN_PIXELS = 12


def need(ok, why):
    if not ok:
        raise ValueError(why)


def text(x):
    return json.dumps(x,sort_keys=True,ensure_ascii=True,separators=(',',':'),allow_nan=False)


def pin(x):
    return sha256(text(x).encode('ascii')).hexdigest()


def read(path):
    def unique(fields):
        obj = dict(fields)
        need(len(obj)==len(fields),'duplicate JSON key')
        return obj
    return json.loads(Path(path).read_bytes(),object_pairs_hook=unique)


def save(path,x):
    with Path(path).open('xb') as stream:
        stream.write((text(x)+'\n').encode('ascii'))


def fields(obj,names):
    need(type(obj) is dict and set(obj)==set(names.split()),'unexpected or missing fields: '+names)


def name(x):
    need(type(x) is str and 0<len(x)<=120 and x.strip()==x and x.isprintable(),'invalid name')
    return x


def code(x):
    need(type(x) is str and re.fullmatch('[a-f0-9]{64}',x) and len(set(x))>1,'missing or invalid commitment')
    return x


def scene(row,train):
    fields(row,'reset front mask objects pixels '+('take protect count' if train else 'requests'))
    ids = [code(row[k]) for k in ('reset','front','mask')]
    need(len(set(ids))==3,'ambiguous observation commitment')
    pair,pixels = row['objects'],row['pixels']
    need(type(pair) is list and len(pair)==2 and len({name(n) for n in pair})==2,'need distinct objects')
    need(type(pixels) is list and len(pixels)==2 and all(type(k) is int and k>=0 for k in pixels),'bad visibility')
    if train:
        need(row['take'] in pair and (row['protect'] is None or row['protect'] in pair and
             row['protect']!=row['take']) and type(row['count']) is int and row['count']>=1,'wrong supervision')
    else:
        need(min(pixels)>=MIN_PIXELS and type(row['requests']) is list and len(row['requests'])==2 and
             len({code(k) for k in row['requests']})==2,'test visibility or pair incomplete')
    return tuple(sorted(pair))


def training(stage):
    if stage is None:
        return False,[],set()
    fields(stage,'name complete expected source examples')
    name(stage['name'])
    code(stage['source'])
    rows = stage['examples']
    need(type(stage['complete']) is bool and type(stage['expected']) is int and stage['expected']>0 and
         type(rows) is list,'wrong stage total or completeness')
    seen,bindings,layouts = set(),{},set()
    for x in rows:
        layouts.add(scene(x,True))
        # Allow different labels on one training frame, not contradictory physical descriptions.
        info = pin({k:x[k] for k in ('reset','front','mask','pixels','objects')})
        for k in ('reset','front'):
            need(bindings.setdefault((k,x[k]),info)==info,'conflicting training identity')
        key = (info,x['take'],x['protect'])
        need(key not in seen,'aggregate duplicated supervision with count')
        seen.add(key)
    n = sum(x['count'] for x in rows)
    need(n<=stage['expected'] and (not stage['complete'] or n==stage['expected']),'training count mismatch')
    return stage['complete'],rows,layouts


def exposure(obj,rows,complete):
    hits = Counter()
    for x in rows:
        if obj not in x['objects']:
            continue
        visible = x['pixels'][x['objects'].index(obj)]>=MIN_PIXELS
        for key,flag in [('present',True),('visible',visible),('target',obj==x['take']),
                         ('protected',obj==x['protect']),('protected_visible',obj==x['protect'] and visible)]:
            hits[key] += x['count']*int(flag)
    if hits['target']:
        role = 'target_supervision'
    elif not complete:
        role = 'unknown'
    elif hits['protected']:
        role = 'protected_visible' if hits['protected_visible'] else 'protected_no_visible_label'
    elif hits['visible']:
        role = 'incidental_visible'
    else:
        role = 'below_visibility_floor' if hits['present'] else 'not_present'
    n = {key:(hits[key] if complete or hits[key] else None) for key in
         ('present','visible','target','protected','protected_visible')}
    return dict(role=role,counts=n,complete=complete)


def index(plan):
    fields(plan,'version actor operation training pairs')
    need(plan['version']==VERSION,'incompatible profile')
    code(plan['actor'])
    name(plan['operation'])
    complete,rows,layouts = training(plan['training'])
    tests = plan['pairs']
    need(type(tests) is list and tests,'no evaluation starts')
    starts = {x['reset'] for x in rows}
    images = {x['front'] for x in rows}
    table,profiles = {},{}
    for q in tests:
        pair = scene(q,False)
        need(q['reset'] not in starts and q['front'] not in images,'repeated test start or training leakage')
        starts.add(q['reset'])
        images.add(q['front'])
        layout = 'seen_pair' if pair in layouts else 'new_pair' if complete else 'unknown'
        for k,obj in enumerate(q['objects']):
            if obj not in profiles:
                profiles[obj] = exposure(obj,rows,complete)
            req = q['requests'][k]
            need(req not in table,'duplicate request')
            table[req] = dict(reset=q['reset'],front=q['front'],target=obj,gold=2*k-1,
                              role=profiles[obj]['role'],combination=layout)
    return table,profiles


def outcomes(table,answers):
    need(type(answers) is list and len(answers)==len(table),'include every request; use null for unknown')
    records = {}
    for x in answers:
        fields(x,'request front side')
        req = code(x['request'])
        choice = x['side']
        need(req in table and req not in records and x['front']==table[req]['front'],'unbound or duplicate answer')
        need(choice is None or type(choice) is str and choice=='abstain' or
             type(choice) is int and choice in (-1,1),'expected +/-1, abstain or null')
        q = table[req]
        records[req] = dict(q,request=req,side=choice,correct=None if choice is None else choice==q['gold'])
    return [records[k] for k in table]


def counts(xs):
    n = len(xs)
    answers = [x['correct'] for x in xs]
    return dict(planned=n,correct=answers.count(True),wrong=sum(x['correct'] is False and x['side']!='abstain' for x in xs),
                abstain=sum(x['side']=='abstain' for x in xs),missing=answers.count(None),
                correct_bounds=[answers.count(True),n-answers.count(False)])


def pairs(xs):
    categories = Counter()
    lower = upper = 0
    for a,b in xs:
        lower += a['correct'] is True and b['correct'] is True
        upper += a['correct'] is not False and b['correct'] is not False
        if a['side'] is None or b['side'] is None:
            label = 'missing'
        elif 'abstain' in (a['side'],b['side']):
            label = 'abstention'
        elif a['side']==b['side']:
            label = 'same_slot'
        else:
            label = 'both_correct' if a['correct'] else 'both_reversed'
        categories[label] += 1
    return dict(starts=len(xs),both_correct_bounds=[lower,upper],**{k:categories[k] for k in
                ('both_correct','both_reversed','same_slot','abstention','missing')})


def score(plan,plan_pin,ledger,seal):
    need(pin(plan)==code(plan_pin) and pin(ledger)==code(seal),'unverified plan or ledger')
    table,profiles = index(plan)
    fields(ledger,'version plan actor source answers')
    need(ledger['version']==VERSION and ledger['plan']==plan_pin and ledger['actor']==plan['actor'],'different evaluation')
    code(ledger['source'])
    out = outcomes(table,ledger['answers'])
    roles,by_start,mixed = defaultdict(list),defaultdict(list),defaultdict(list)
    for r in out:
        roles[r['role']].append(r)
        by_start[r['reset']].append(r)
    for z in by_start.values():
        key = z[0]['combination']+':'+ '+'.join(sorted(x['role'] for x in z))
        mixed[key].append(z)
    return dict(version=VERSION,plan=plan_pin,actor=plan['actor'],seal=seal,operation=plan['operation'],
                training_stage=plan['training']['name'] if plan['training'] else None,
                model_pretraining='unknown',physical_score=None,certified=False,exposure=profiles,
                requests=counts(out),starts=pairs(list(by_start.values())),
                by_role={k:counts(x) for k,x in roles.items()},by_pair={k:pairs(x) for k,x in mixed.items()},rows=out)


def compact(card):
    n,p = card['requests'],card['starts']
    lo,hi = n['correct_bounds']
    a,b = p['both_correct_bounds']
    lines = [f"{card['operation']} | route only; physical outcome and pretraining exposure unknown",
             f"Correct {lo}..{hi}/{n['planned']}; abstain {n['abstain']}, unknown {n['missing']}",
             f"Both directions {a}..{b}/{p['starts']}; same slot {p['same_slot']}, reversed {p['both_reversed']}"]
    for key,g in sorted(card['by_pair'].items()):
        x,y = g['both_correct_bounds']
        lines.append(f"{key}: both {x}..{y}/{g['starts']}")
    return '\n'.join(lines)


def configure(parser):
    parser.add_argument('plan',type=Path)
    parser.add_argument('--pin',required=True)
    parser.add_argument('--answers',type=Path)
    parser.add_argument('--seal')
    parser.add_argument('--out',type=Path)
    parser.add_argument('--text',action='store_true')


def run(args):
    plan = read(args.plan)
    if args.answers is None:
        need(args.seal is None and not args.text and pin(plan)==code(args.pin),'wrong plan pin or extra flags')
        table,profiles = index(plan)
        result = dict(plan=args.pin,requests=len(table),exposure=profiles)
    else:
        result = score(plan,args.pin,read(args.answers),args.seal)
    if args.out:
        save(args.out,result)
    print(compact(result) if args.text else text(result))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    configure(cli)
    run(cli.parse_args())
