"""Balanced hypothetical rule control. No scene truth, simulator, actions or physical success metric."""
from __future__ import annotations

import argparse
from collections import Counter
from itertools import product
import json
from pathlib import Path

from vla_diag_route import TOOLS, fraction, require, sha
from routing import PROMPT, other

GRAY = bytes([128]) * (2*256*256*3)
ORDERS = ('positive_first','negative_first')
PLACES = ('assumption_first','assumption_last')
PATTERNS = ('correct','inverted','always_plate','always_stove','rule_only','assumption_only','other','invalid')


def wording(order, place, holding, positive):
    clauses = [f'If gripping, use {positive}.',f'If not gripping, use {other(positive)}.']
    if order=='negative_first':
        clauses.reverse()
    assume = 'Assume the robot fingers are '+('' if holding else 'not ')+'gripping the black bowl right now.'
    clauses.insert(0 if place=='assumption_first' else 2,assume)
    return 'For this hypothetical decision, ignore both images. '+' '.join(clauses)+' Reply PLATE or STOVE.'


def grid():
    cells = {}
    for o,p,h,t in product(ORDERS,PLACES,(True,False),TOOLS):
        msg = wording(o,p,h,t)
        uid = sha(msg.encode())
        cells[uid] = (o,p,h,t,msg)
    require(len(cells)==16,'Non-unique prompts')
    return cells


def state(msg):
    return dict(instruction=msg, position_m=None, xyzw=None, fingers_m=None, remaining_ticks=None, previous=None)


def packet(msg, images=GRAY):
    require(type(images) is bytes and len(images)==len(GRAY),'Expected two RGB views')
    return json.dumps(state(msg),sort_keys=True).encode()+b'\n'+images


def questions():
    return dict(schema='vla-diag-hypothetical-v1',prompt= PROMPT, images=dict(shape=[2,256,256,3],dtype='uint8',
                fill=128),requests=[dict(id=k,state=state(row[-1])) for k,row in sorted(grid().items())])


def category(table):
    values = set(table.values())
    if not values <= set(TOOLS):
        return 'invalid'
    if len(values)==1:
        return 'always_'+next(iter(values)).lower()
    if all(v==(t if h else other(t)) for (h,t),v in table.items()):
        return 'correct'
    if all(v==(other(t) if h else t) for (h,t),v in table.items()):
        return 'inverted'
    if all(table[True,t]==table[False,t] for t in TOOLS):
        return 'rule_only'
    if all(table[h,TOOLS[0]]==table[h,TOOLS[1]] for h in (True,False)):
        return 'assumption_only'
    return 'other'


def summarize(contexts):
    cells = grid()
    require(contexts,'No contexts')
    counts = Counter()
    n = 0
    by_order = {o:0 for o in ORDERS}
    by_place = {p:0 for p in PLACES}
    for answers in contexts:
        require(isinstance(answers,list) and len(answers)==16 and
                all(set(a)=={'id','answer'} and isinstance(a['answer'],str) for a in answers) and
                {a['id'] for a in answers}==cells.keys(),'Missing, duplicate or unexpected questions')
        tables = {(o,p):{} for o,p in product(ORDERS,PLACES)}
        for a in answers:
            o,p,h,t,_ = cells[a['id']]
            tables[o,p][h,t] = a['answer'].strip()
        for (o,p),table in tables.items():
            n += 1
            counts[category(table)] += 1
            counts['rejected'] += sum(v not in TOOLS for v in table.values())
            ok = {(h,t):v==(t if h else other(t)) for (h,t),v in table.items()}
            counts['items'] += sum(ok.values())
            by_order[o] += sum(ok.values())
            by_place[p] += sum(ok.values())
            for k in table:
                h,t = k
                for factor,b in [('assumption',(not h,t)),('rule',(h,other(t)))]:
                    if k < b:  # each unordered edge once
                        counts[factor,'changed'] += {table[k],table[b]}==set(TOOLS)
                        counts[factor,'both_correct'] += ok[k] and ok[b]
    return dict(physical_runs=0,correct=fraction(counts['items'],4*n),rejected=counts['rejected'],
                full_quartets=fraction(counts['correct'],n),patterns={p:counts[p] for p in PATTERNS},
                correct_by_clause_order={o:fraction(k,2*n) for o,k in by_order.items()},
                correct_by_assumption_position={p:fraction(k,2*n) for p,k in by_place.items()},
                pairs={k:{s:fraction(counts[k,s],2*n) for s in ('changed','both_correct')}
                       for k in ('rule','assumption')})


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command',required=True)
    sub.add_parser('questions',help='Output the 16 fixed gray-image requests; never send IDs to the model')
    sub.add_parser('score',help='Score a list of 16 {id,answer} records').add_argument('answers',type=Path)
    args = parser.parse_args()
    obj = questions() if args.command=='questions' else summarize([json.loads(args.answers.read_bytes())])
    print(json.dumps(obj,indent=2,sort_keys=True,allow_nan=False))
