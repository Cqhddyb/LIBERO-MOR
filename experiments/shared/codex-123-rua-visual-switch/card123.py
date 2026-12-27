"""Recount the paired visual challenge or score an input-bound third-party submission."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from statistics import median

from exam123 import HERE, PANEL, PINS, encode, load, locked, need, old, sha, verify
from panel123 import rebuilt
from vla_diag_rua_visual import BUTTONS, answer, rate, score

LEDGERS = {'2b':'d0c7cb125da6277765917fc8076164218e78bdeffdb44b514c7053df1320b1d1',
           '8b':'ffab3f42aa433f35e8e78cf49feee738f3f5445a8de70e02d5f7191b893752e9'}


def by_order(rows):
    pairs = defaultdict(dict)
    counts = Counter()
    for state,first,button,correct in rows:
        need(first not in pairs[state],'duplicate order')
        pairs[state][first] = button==correct
        counts[button] += 1
    need(all(len(p)==2 for p in pairs.values()),'missing order')
    return dict(single=rate(r for p in pairs.values() for r in p.values()),
                both_orders=rate(all(p.values()) for p in pairs.values()),buttons={b:counts[b] for b in BUTTONS})


def decisions(spec,buttons):
    main,receiver,preview,blank = [],[],[],{}
    for j,b in zip(spec['jobs'],buttons,strict=True):
        need(b in BUTTONS,'bad choice')
        k,i,w,f = (j[name] for name in ('kind','index','want','first'))
        if k=='blank':
            blank[w,f] = b
        elif k=='preview':
            preview.append(((j['preview'],w),f,b,answer(j['preview'],w,f)))
        else:
            state = spec['states'][i]
            landed = state['landing']
            if k=='receiver':
                receiver.append((i,f,b,'A' if f==landed else 'B'))
            else:
                need(k=='visual','unknown track')
                main.append(dict(group=state['group'],landing=landed,want=w,first=f,button=b))
    need([len(x) for x in (main,receiver,preview,blank)]==[24,12,8,4],'incomplete tracks')
    reused = [dict(r,button=blank[r['want'],r['first']]) for r in main]
    valid = [(x['button'],y['button']) for x,y in zip(main,reused,strict=True)
             if 'INVALID' not in (x['button'],y['button'])]
    return dict(visual=score(main),receiver=by_order(receiver),privileged_preview=by_order(preview),
                blank_unique=dict(n=4,buttons={b:list(blank.values()).count(b) for b in BUTTONS}),
                blank_reused=score(reused),changed_from_blank_valid_only=rate(a!=b for a,b in valid))


def submission(spec,rows):
    answers = {}
    for row in rows:
        need(type(row) is dict and set(row)=={'question','answer'} and type(row['question']) is str and
             type(row['answer']) is str and row['question'] not in answers,'duplicate or malformed response')
        key = row['answer'].strip()
        answers[row['question']] = key if key in ('A','B') else 'INVALID'
    need(set(answers)=={j['request'] for j in spec['jobs']},'missing or unrelated request')
    return decisions(spec,[answers[j['request']] for j in spec['jobs']])


def calculate(spec,docs):
    pilots = json.loads((HERE/'pilots.json').read_bytes())
    need(set(pilots)==set(docs)==set(PINS),'unknown panel')
    profiles = {}
    counts = None
    for size,doc in docs.items():
        need(verify(spec,size,doc,48)==pilots[size] and sha(encode(doc)+b'\n')==LEDGERS[size], 'unbound ledger')
        replies = [r['reply'] for r in doc['records']]
        tokens = [r['input_tokens'] for r in replies]
        need(counts is None or tokens==counts,'different token lengths')
        counts = tokens
        result = decisions(spec,[r['button'] for r in replies])
        result['cost'] = dict(unique=len(replies),input_tokens=sum(tokens),
                              output_tokens=sum(r['tokens'] for r in replies),median_ms=median(r['ms'] for r in replies),
                              at_token_limit=sum(r['tokens']==12 for r in replies),
                              invalid_at_limit=sum(r['button']=='INVALID' and r['tokens']==12 for r in replies))
        profiles[size] = result
    return dict(inputs=PANEL,ledgers=LEDGERS,models=PINS,unique_inputs=48,new_model_calls=96,
                new_episodes=0,groups=3,states=6,latency_comparable=False,results=profiles)


def check(sources=None):
    spec = locked()
    paths = {s:HERE/(s+'.json') for s in PINS}
    if sources:
        docs = {s:load(folder,48) for s,folder in zip(PINS,sources,strict=True)}
        report = calculate(spec,docs)
        for size,path in paths.items():
            old.write(path,docs[size])
        old.write(HERE/'card.json',report)
    report = calculate(spec,{s:rebuilt.r.pinned(f,LEDGERS[s]) for s,f in paths.items()})
    need(encode(report)+b'\n'==(HERE/'card.json').read_bytes().replace(b'\r\n',b'\n'),'score drift')
    return report


def display(report):
    for name,r in report['results'].items():
        v = r['visual']
        print('123 |',name,'| visual',v['single']['n'],'/24',v['actions'],
              '| same text, both images correct',v['same_text_switch_image']['both_correct'],'/12',
              '| receiver',r['receiver']['single']['n'],'/12',
              '| privileged preview',r['privileged_preview']['single']['n'],'/8')


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    m = ap.add_mutually_exclusive_group()
    m.add_argument('--export',type=Path,nargs=2,metavar=('TWO_B','EIGHT_B'))
    m.add_argument('--answers',type=Path)
    a = ap.parse_args()
    if a.answers:
        print(json.dumps(submission(locked(),rebuilt.read_submission(a.answers)),indent=2))
    else:
        display(check(a.export))
