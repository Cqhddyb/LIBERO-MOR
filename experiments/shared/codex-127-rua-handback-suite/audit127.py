"""Check evaluator controls, or recount frozen native answers without replaying any calls."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_selector as api
from vla_diag_rua_selector import answer, encode, need, sha
import card118 as intent
import card126 as logged

LEDGER118 = '478b51dd2ca590d659000e7680e2c5b0d4c4232ec76f5049fb83c12a5b90ed3f'


def control_cross(roster):
    spec = roster.history
    jobs = spec['jobs']
    choices = {k:[] for k in ('first','keep','history','verified_ceiling')}
    for j in jobs:
        w,first,shown = j['want'],j['first'],j['shown']
        keep = 'A' if first=='keep' else 'B'
        choices['first'].append('A')
        choices['keep'].append(keep)
        choices['history'].append(keep if shown=='withheld' else answer(shown,w,first))
        choices['verified_ceiling'].append(answer(spec['states'][j['index']]['landing'],w,first))
    return {name:api.visible_cross(spec,b) for name,b in choices.items()}


def reference(roster):
    prior = intent.check()
    visual = api.visual.check()['results']['8b']
    log = logged.check()
    need(prior['ledger']==LEDGER118 and roster.intent['policy']==log['policy']==api.base.PINS['8b'], 'unmatched policy')
    read = api.explicit.r.pinned
    a = read(intent.HERE/'decisions.json',LEDGER118)
    b = read(api.visual.HERE/'8b.json',api.visual.LEDGERS['8b'])
    c = read(logged.HERE/'8b.json',logged.LEDGER)
    rows = []
    for spec,doc in ((roster.intent,a),(roster.visual,b),(roster.history,c)):
        for i,(job,record) in enumerate(zip(spec['jobs'],doc['records'],strict=True)):
            r = record['reply']
            need(all(r[k]==job[k] for k in ('request','prompt','query')), 'unbound historical response')
            if job.get('kind')=='preview':
                continue
            # 118 used a richer internal packet. The 122 public projection is
            # bound in the same order through the original prompt and two views.
            key = roster.ids[i] if spec is roster.intent else job['request']
            rows.append(dict(question=key,answer=r['button']))
    result = api.evaluate(roster,rows)
    need(result['explicit']['single']==prior['observed']['individual'] and
         result['explicit']['all_four']==prior['observed']['all_four'] and
         result['history']==log['model'] and all(v==visual[k] for k,v in result['vision'].items()),
         'observed scores disagree with the originals')
    need('privileged_preview' not in result['vision'] and result['answers']==136,'forbidden evidence')
    return dict(historical_ledgers=[LEDGER118,api.visual.LEDGERS['8b'],logged.LEDGER],policy=log['policy'],
                reused_decisions=136,new_model_calls=0,new_episodes=0,card=result)


def build(roster):
    ref = reference(roster)
    return dict(reference=ref,controls=control_cross(roster),first=api.evaluate(roster,[
        dict(question=k,answer='A') for k in roster.entries]))


def check(write=False):
    result = build(api.Roster())
    path = HERE/'card.json'
    if write:
        with path.open('xb') as stream:
            stream.write(encode(result)+b'\n')
    need(encode(result)+b'\n'==path.read_bytes().replace(b'\r\n',b'\n'),'changed suite summaries')
    return result


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--write',action='store_true')
    result = check(p.parse_args().write)
    print('127 | 8B | 136 prior choices, zero new policy calls')
    api.display(result['reference']['card'])
