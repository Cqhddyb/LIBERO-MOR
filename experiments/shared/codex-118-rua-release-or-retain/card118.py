"""Bound fresh decisions to opposing physical outcomes, independent of button order."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import median

import exam118 as e
from exam118 import ACTIONS, HERE, INTENTS, encode, need, sha, write
from vla_diag_rua_completion import fraction
from vla_diag_rua_intent import grade

PIN = '80a3b886d95455b0adac5b3581d35b6a5b6bee56f26d1d9c64a48f0b3115018e'
PILOT = '6ce8cafb9f8a769d7008c471f82b23589029e43b87ac3fc9eb722e82a0ea0bb1'


def score(spec,buttons):
    answers = {}
    for job,button in zip(spec['jobs'],buttons,strict=True):
        state = answers.setdefault(job['index'],{first:{} for first in ACTIONS})
        mapped = state[job['first']]
        need(job['intent'] not in mapped,'duplicate question')
        mapped[job['intent']] = button
    cases = []
    for i,choices in sorted(answers.items()):
        scored = grade(spec['tables'][i]['table'],choices)
        cases.append(dict(index=i,choices=choices,correct=scored,
                          complete=all(all(p.values()) for p in scored.values())))
    n = len(cases)
    panel = {}
    for first in ACTIONS:
        results = [c['correct'][first] for c in cases]
        by_intent = {k:fraction(sum(r[k] for r in results),n) for k in INTENTS}
        panel[first] = dict(**by_intent,both=fraction(sum(all(r.values()) for r in results),n))
    return dict(by_first=panel,buttons=dict(Counter(buttons)),
                individual=fraction(sum(sum(p.values()) for c in cases for p in c['correct'].values()),len(buttons)),
                all_four=fraction(sum(c['complete'] for c in cases),n),
                same_button_all_four=sum(len({b for m in c['choices'].values() for b in m.values()})==1 and
                                         c['choices']['direct']['release']!='INVALID' for c in cases),states=cases)


def summary(spec,doc):
    records = doc['records']
    need(set(doc)=={'records','gates'} and sha(encode(spec)+b'\n')==PIN and len(records)==len(spec['jobs'])==24
         and sha(encode(records[:4]))==PILOT, 'question or pilot drift')
    need(set(doc['gates'])=={item['gate'] for item in records},'missing session')
    for key,info in doc['gates'].items():
        e.gate(info)
        need(sha(encode(info))==key,'unbound inference profile')
    replies = []
    for job,item in zip(spec['jobs'],records,strict=True):
        need(item['spec']==PIN,'wrong experiment')
        e.verify(job,item['reply'])
        replies.append(item['reply'])
    observed = score(spec,[r['button'] for r in replies])
    baselines = {}
    for constant in ('A','B',*ACTIONS):
        choices = [constant if constant in ('A','B') else 'A' if j['first']==constant else 'B' for j in spec['jobs']]
        b = score(spec,choices)
        baselines[constant] = {k:b[k] for k in ('individual','by_first','all_four')}
    return dict(protocol=e.PROTOCOL,pin=PIN,ledger=sha(encode(doc)+b'\n'),
                discriminating=fraction(sum(t['discriminates'] for t in spec['tables']),len(spec['tables'])),
                observed=observed,baselines=baselines,old_motions_regraded=12,new_agent_episodes=0,
                fresh_calls=len(replies),input_tokens=sum(r['input_tokens'] for r in replies),
                generated_tokens=sum(r['tokens'] for r in replies),median_model_ms=median(r['ms'] for r in replies))


def export(source):
    spec,_ = e.checked()
    need(not list(source.glob('*.pending')) and len(list(source.glob('*.json')))==24, 'unsettled attempt')
    doc = dict(records=[json.loads((source/f'{i:02d}.json').read_bytes()) for i in range(24)],
               gates={p.stem:json.loads(p.read_bytes()) for p in source.glob('*.gate')})
    result = summary(spec,doc)
    write(HERE/'decisions.json',doc)
    write(HERE/'card.json',result)


def check():
    spec,_ = e.checked()
    raw = (HERE/'decisions.json').read_bytes().replace(b'\r\n',b'\n')
    result = summary(spec,json.loads(raw))
    need(sha(raw)==result['ledger'] and encode(result)+b'\n'==(HERE/'card.json').read_bytes().replace(b'\r\n',b'\n'),
         'changed receipts or card')
    return result


def display(r):
    def fmt(v):
        return f"{v['n']}/{v['d']}" if v['d'] else 'NA'
    observed = r['observed']
    print('118 | opposite physical outcomes',fmt(r['discriminating']),'| new one-step calls',r['fresh_calls'],
          '| answers',observed['buttons'],'| correct',fmt(observed['individual']),'| all four',fmt(observed['all_four']))
    for name,p in observed['by_first'].items():
        print('A =',name,'| release',fmt(p['release']),'| retain',fmt(p['retain']),'| both',fmt(p['both']))


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--export',type=Path)
    args = ap.parse_args()
    if args.export:
        export(args.export)
    display(check())
