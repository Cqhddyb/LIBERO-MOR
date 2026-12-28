"""Reconcile the negative control with the corresponding untouched fixed-command branch."""
from collections import Counter
import gzip
import json
import sys

import run238 as run
from run238 import HERE, bank, encode, need, pin, skill

PILOT = 'c13e2ad7204b752771ca4979291039537c6f3244318dcf051b47bbff671257f8'
PLAN = '6face46dd82ff32a3c9f3facac4e76f1a0ca59aa10f72e03c69eb802dfd2357b'


def first(term):
    t = term['strict_first']
    need(t is None or (type(t) is int and 10<=t<=280), 'wrong strict time')
    follow = t is not None and t<=260
    need(term['followed'] is follow and (type(term['strict20']) is bool if follow else term['strict20'] is None)
         and (t is not None or not term['strict']), 'unobserved follow-up is not failure')
    return t


def window(terms):
    stamps = [first(t) for t in terms]
    return dict(strict20=sum(t['strict20'] is True for t in terms), followed=sum(t['followed'] for t in terms),
                late=sum(k is not None and k>260 for k in stamps), never=stamps.count(None))


def paired(a,b):
    need(len(a)==len(b)>0 and all(type(x) is bool for x in a+b),'incomplete paired outcomes')
    cells = Counter(zip(a,b,strict=True))
    return dict(before=sum(a),after=sum(b),lost=cells[True,False],gained=cells[False,True])


def summarize(records):
    items = [run.validate(i,row) for i,row in records]
    physical = [(run.project(bank.reference()[0][i],bank.reference()[1][i]['physical']),row['physical'])
                for i,row in records]
    a,b = [[pair[m]['process']['terminal'] for pair in physical] for m in (0,1)]
    values = {key:paired([x[key] for x,y in items],[y[key] for x,y in items]) for key in items[0][0]}
    times = [(first(x),first(y)) for x,y in zip(a,b,strict=True)]
    delta = [y-x for x,y in times if x is not None and y is not None]
    return dict(routes=len(records),events=values,states_changed=sum(x['states']!=y['states'] for x,y in physical),
                first_strict=dict(comparable=len(delta),delta_ticks=Counter(map(str,delta)),
                                  baseline=window(a),omitted_inverse=window(b)))


def audit(pilot,rest):
    need(run.locked()[1]==PLAN and run.check_group(0,pilot)==PILOT and type(rest) is list and len(rest)==19,
         'unregistered plan, pilot or partial results')
    records = {}
    for g,rows in enumerate([pilot,*rest]):
        run.check_group(g,rows)
        for i,row in zip(run.slots(g),rows,strict=True):
            records[i] = row
    need(len(records)==len(set(d['ticket']['key'] for d in records.values()))==40, 'wrong denominator')
    splits = {}
    for name,lo,hi in [('development',0,4),('transfer',4,20)]:
        splits[name] = {}
        for k,label in enumerate(('normal','blocked')):
            ids = [run.slots(g)[k] for g in range(lo,hi)]
            splits[name][label] = summarize([(i,records[i]) for i in ids])
    grants = [grant for row in records.values() for grant in row['grants']]
    return dict(schema='rua-gripper-control-card-v1',plan=PLAN,pilot=PILOT,rest=pin(rest),
                trials=len(records),references_reused=len(records),ticks=280*len(records),
                closures=len(grants),actionable=sum(x['can_act'] for x in grants),
                new_agent_queries=0,agent_score=None,splits=splits)


def check(write=False):
    raw = gzip.decompress((HERE/'rest.json.gz').read_bytes())
    rest = json.loads(raw)
    need(raw==encode(rest)+b'\n','noncanonical group data')
    doc = audit(skill.read(HERE/'pilot.json'),rest)
    if write:
        run.live.save(HERE/'card.json',doc)
    need(encode(doc)==encode(skill.read(HERE/'card.json')), 'changed summary')
    return doc


def display(doc):
    for split,conditions in doc['splits'].items():
        for name,row in conditions.items():
            print('238 | direct gripper negative control |',split,name,'| n',row['routes'],
                  '| strict',row['events']['strict'],'| follow-up',row['first_strict'])


if __name__=='__main__':
    need(sys.argv[1:] in ([],['--write']),'unknown command')
    card = check(bool(sys.argv[1:]))
    display(card)
    print(pin(card))
