"""Rebuild the paired comparison from the two independently bound decision ledgers."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import median

from exam119 import HERE, MODEL, REFERENCE, encode, exam, load, need, old, panel, sha, verify
from vla_diag_rua_intent import order_card

PILOT = 'f6f98f57ff8802c22dd1cb203ad12479d03cca37b95089310ea52c23361af602'
LEDGER = '89bd8b7d11cc6959542bf9ad296118a7d1d2768292b235c0dd597390c735a68c'


def profile(spec,rows):
    replies = [x['reply'] for x in rows]
    buttons = [r['button'] for r in replies]
    r = old.score(spec,buttons)
    cases = [dict(state=spec['tables'][r0['index']]['parent'],table=spec['tables'][r0['index']]['table'],
                  responses=r0['choices']) for r0 in r['states']]
    audit = order_card(cases)
    need(audit['single']==r['individual'] and audit['all_four']==r['all_four'], 'score disagreement')
    return dict(buttons=audit['buttons'],by_first=r['by_first'],individual=audit['single'],all_four=audit['all_four'],
                same_button_all_four=r['same_button_all_four'],state_intent_pairs=audit['both_orders']['d'],
                reversal=audit['pairs'],
                input_tokens=sum(x['input_tokens'] for x in replies),output_tokens=sum(x['tokens'] for x in replies),
                median_model_ms=median(x['ms'] for x in replies))


def summarize(doc):
    spec,identity = panel()
    need(verify(spec,identity,doc,24)==PILOT and sha(encode(doc)+b'\n')==LEDGER, 'unregistered call')
    base = json.loads((exam.HERE/'decisions.json').read_bytes())
    counts = Counter()
    for j,x,y in zip(spec['jobs'],doc['records'],base['records'],strict=True):
        a,b = x['reply'],y['reply']
        need(all(a[k]==b[k] for k in ('prompt','query','request','input_tokens')), 'unmatched inputs')
        # Independent cross-check: the first physical action succeeds iff A is the answer.
        table = spec['tables'][j['index']]['table']
        key = 'A' if table[j['first']][j['intent']] else 'B'
        counts[(a['button']==key,b['button']==key)] += 1
    left,right = (profile(spec,r['records']) for r in (doc,base))
    for i,profile_row in enumerate((left,right)):
        need(sum(n for k,n in counts.items() if k[i])==profile_row['individual']['n'], 'grader mismatch')
    return dict(source=old.PIN,ledger_2b=LEDGER,ledger_8b=REFERENCE,policy_2b=MODEL,policy_8b=spec['policy'],
                new_calls=24,prior_calls=24,new_episodes=0,states=6,planner_2b=left,planner_8b=right,
                paired=dict(both_correct=counts[True,True],only_2b=counts[True,False],only_8b=counts[False,True],
                            neither=counts[False,False]),latency_comparable=False)


def check():
    raw = (HERE/'decisions.json').read_bytes().replace(b'\r\n',b'\n')
    result = summarize(json.loads(raw))
    need(sha(raw)==LEDGER and encode(result)+b'\n'==(HERE/'card.json').read_bytes().replace(b'\r\n',b'\n'),
         'receipt or report drift')
    return result


def display(result):
    print('119 | same six held states, 24 matched questions |',result['paired'])
    for name in ('planner_2b','planner_8b'):
        r = result[name]
        print(name,'|',r['buttons'],'| correct',r['individual']['n'],'/ 24 | both orders correct',
              r['reversal']['both_correct'],'/ 12 | all four',r['all_four']['n'],'/ 6')


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--export',type=Path)
    args = ap.parse_args()
    if args.export:
        doc = load(args.export,24)
        result = summarize(doc)
        exam.write(HERE/'decisions.json',doc)
        exam.write(HERE/'card.json',result)
    display(check())
