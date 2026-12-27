"""Determine physical work from verified requests, never from terminal success."""
from __future__ import annotations

import argparse
from pathlib import Path
import re

import forks132 as run
from forks132 import HERE, encode, live, need, room, sha, skill
import card131 as parent


def enacted(r):
    pick,place,word,_ = live.words(r)
    if 'INVALID' in (pick,place):
        return 'invalid'
    return {'RETRY':'direct','RETRACT':'delegate','INVALID':'invalid'}[word]


def source(r,pin):
    p = r['physical']
    need(set(pin)=={'requested','prefix'} and pin['requested']==p['requested'] and
         re.fullmatch('[0-9a-f]{64}',pin['prefix']), 'unverified parent tape')
    return dict(init=r['init'],fault=r['fault'],tools=live.words(r)[:2],prefixes=p['prefixes'],
                requested_prefix=pin['prefix'],requested=p['requested'],key=r['key'],
                held=p['held'],grip_blocks=p['grip_blocks'][:12])


def stream(p):
    return [p[k] for k in ('states','commands','requested')]


def eligible(r):
    return ('INVALID' not in live.words(r)[:2] and r['physical']['changed']==list(range(221,241)))


def build(ledger,records,pins):
    rows = [item['row'] for item in records]
    need(len(rows)==40 and [r['key'] for r in rows]==[c.key for c in room.PLAN] and
         set(pins)=={r['key'] for r in rows[1::2]},'incomplete ledger')
    available,existing = {},{}
    for r in rows[1::2]:
        s = source(r,pins[r['key']])
        choice = enacted(r)
        if not eligible(r) or choice=='invalid':
            continue
        motion = run.key(s,choice)
        need(stream(existing.setdefault(motion,r)['physical'])==stream(r['physical']), 'motion collision')
        need(available.setdefault((motion,r['goal']),r)['physical']==r['physical'], 'different factual result')
    jobs,cells,conditions = {},{},[]
    for normal,r in zip(rows[::2],rows[1::2],strict=True):
        decision = enacted(r)
        p = r['physical']
        cond = dict(normal=normal['key'],fault=r['key'],init=r['init'],goal=r['goal'],selection=decision,
                    opportunity=parent.host.old.parent.release_forks.reason(normal,r),actions={})
        conditions.append(cond)
        if not eligible(r):
            cond['excluded'] = 'invalid_route' if 'INVALID' in live.words(r)[:2] else 'not_triggered'
            continue
        s = source(r,pins[r['key']])
        for action in run.ACTIONS:
            motion = run.key(s,action)
            label = sha(encode([motion,r['goal']]))
            cond['actions'][action] = label
            factual = available.get((motion,r['goal']))
            if factual is not None:
                cells[label] = dict(origin='factual',key=factual['key'],goal=r['goal'],motion=motion)
                continue
            known = existing.get(motion)
            cells[label] = dict(origin='rejudge' if known else 'new',key=motion,goal=r['goal'],motion=motion)
            job = jobs.setdefault(motion,dict(key=motion,action=action,source=s,goals=[],masks={},
                                 known_motion=stream(known['physical']) if known else None,
                                 reuse=known['key'] if known else None))
            need(job['source']['held']==p['held'] and job['source']['grip_blocks']==p['grip_blocks'][:12],
                 'different handover in grouped motion')
            if r['goal'] not in job['masks']:
                job['goals'].append(r['goal'])
                job['masks'][r['goal']] = p['target_mask']
            need(job['masks'][r['goal']]==p['target_mask'],'different target contact')
    return dict(protocol=run.PROTOCOL,ledger=ledger,pins=pins,conditions=conditions,cells=cells,jobs=list(jobs.values()))


def checked():
    card, records = parent.checked_data()
    spec = skill.read(HERE/'freeze.json')
    need(encode(spec)==encode(build(card['ledger'],records,spec['pins'])), 'changed branch schedule')
    return spec,{r['row']['key']:r['row'] for r in records}


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--pins',type=Path)
    args = ap.parse_args()
    if args.pins:
        result,items = parent.checked_data()
        live.save(HERE/'freeze.json',build(result['ledger'],items,skill.read(args.pins)))
    spec,_ = checked()
    print('schedule',sha(encode(spec)+b'\n'),'interrupted',len(spec['conditions']),'cells',len(spec['cells']),
          'checks',len(spec['jobs']),'known',sum(j['known_motion'] is not None for j in spec['jobs']))
