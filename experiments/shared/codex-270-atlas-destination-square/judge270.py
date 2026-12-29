"""Evaluator for the new common-bin cells. In particular the *other bin* is a bystander."""
from math import isfinite
import re

from plan270 import SHARED, bank, judge, need, square


def score(scene, goal, streams):
    need(scene in square.SCENES and goal in SHARED, 'not a shared-bin request')
    s = square.SCENES[scene]
    a,b,tray,basket,cup = names = list(map(bank.inst,s.objects))
    dest,other = (tray,basket) if goal=='ap-bp' else (basket,tray)
    need(set(streams)=={'atoms','fingers','collateral','robot'}, 'wrong streams')
    atoms,fingers,contact = (streams[k] for k in ('atoms','fingers','robot'))
    judge.checked_columns(atoms,judge.ATOMS)
    judge.checked_columns(fingers,names)
    side = streams['collateral']
    need(set(side)=={'by_body','contact_ticks','minimal_effect'} and
         set(contact)==set(side['by_body'])=={other,cup}, 'invalid bystanders')
    for name,body in side['by_body'].items():
        word = contact[name]
        need(type(word) is str and re.fullmatch('[01]{560}',word) and
             all(x=='0' or y=='1' for x,y in zip(fingers[name],word,strict=True)), 'unconfirmed robot contact')
        need(set(body)=={'max_mm','max_deg','within_limits','contact_ticks'} and
             type(body['contact_ticks']) is int and body['contact_ticks']==word.count('1') and
             all(type(body[k]) in (int,float) and isfinite(body[k]) and body[k]>=0 for k in ('max_mm','max_deg'))
             and body['max_deg']<=180 and body['within_limits'] is (max(body['max_mm'],body['max_deg'])<=10+1e-9),
             'invalid motion evidence')
    ticks = sum('1' in pair for pair in zip(*contact.values(),strict=True))
    minor = ticks<=2 and all(o['within_limits'] for o in side['by_body'].values())
    need(type(side['contact_ticks']) is int and side['contact_ticks']==ticks and side['minimal_effect'] is minor,
         'wrong touch union or low-impact label')
    masks = [{k:int(v[t]) for k,v in fingers.items() if v[t]!='0'} for t in range(560)]
    goals = goal.split('-')
    together = [x in '13' and y in '13' for x,y in zip(*(atoms[g] for g in goals),strict=True)]
    f = judge.metrics.score_episode_events(together,masks,primary_targets=[a,b],allowed_receivers=[dest])
    wrong = any(c in '13' for k in set(atoms)-set(goals) for c in atoms[k][-10:])
    free = all(fingers[k].endswith('0'*10) for k in (a,b))
    supported = all(atoms[k].endswith('3'*10) for k in goals)
    return dict(strict=f['strict'],first_strict=f['strict_first'],followed=f['followed'],strict20=f['strict20'],
                lost=f['endpoint_strict_loss'],tolerant=f['goal_maintained'] and free and minor,
                other_run3=f['other_run3'],supported=supported,reversed_predicate=wrong)


def witness(j, streams, events):
    flags = score(j['scene'],j['goal'],streams)
    s = square.SCENES[j['scene']]
    need(type(events) is list and len(events)==2, 'missing segment')
    for k,(name,e) in enumerate(zip((s.a,s.b),events,strict=True)):
        digits = streams['fingers'][bank.inst(name)][k*280:(k+1)*280]
        start = digits.find('333')
        need(type(e) is list and len(e)==3 and e[0]==(None if start<0 else start+3), 'confirmation')
        prev = 3
        for t in e:
            need(t is None or type(t) is int and prev<=t<=280 and digits[t-3:t]=='333', 'unconfirmed carry')
            prev = t if t is not None else 281
    grip,lift,carry = [all(x is not None for x in v) for v in zip(*events,strict=True)]
    return dict(flags,both_gripped=grip,both_lifted=lift,both_carried=carry,
                witnessed=carry and flags['strict'] and flags['supported'] and not flags['reversed_predicate'])
