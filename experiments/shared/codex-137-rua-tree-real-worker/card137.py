"""Reconstruct the routed model inputs, scoring against the goal rather than the chosen motion."""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import exam137 as e
from exam137 import HERE, encode, need, sha, skill, tree
from vla_diag_rua_continuations import transitions

PILOT = 'ef27476951b121506e01ccfc43aac8ed2f1b9c10a49eeae64aee032db98d71bf'
SYNTHETIC = 'e6f1130f2be0470b470d86eca4f23ae7f464cd2f74bfca67de3311c8d4421a5d'


def agreement(a,b):
    seen = {}
    for left,right in zip(a,b,strict=True):
        need(left['case']==right['case'],'mismatched condition')
        for j,(x,y) in enumerate(zip(left['refs'],right['refs'])):
            if x==y:
                pair = left['history'][j],right['history'][j]
                need(seen.setdefault((j,x),pair)==pair,'contradictory archived decisions')
    def metric(k):
        pairs = [p for (j,_),p in seen.items() if j==k]
        legal = [p for p in pairs if 'INVALID' not in p]
        return dict(distinct_identical_inputs=len(pairs),invalid_either=len(pairs)-len(legal),
                    agree_when_legal=tree.fraction(sum(x==y for x,y in legal),len(legal)),
                    answers_8b_to_2b=dict(Counter(x+'->'+y for x,y in pairs)))
    rate = {}
    for event in ('strict','other_run3'):
        def result(r):
            return r['physical']['process']['terminal'][event]
        rate[event] = transitions((result(x),result(y)) for x,y in zip(a,b,strict=True)
                                  if x['physical'] is not None and y['physical'] is not None)
    return dict(requested_conditions=len(a),observed_on_both=sum(x['physical'] is not None and y['physical'] is not None
                for x,y in zip(a,b,strict=True)),paired_8b_to_2b=rate,
                matched_inputs={name:metric(k) for k,name in enumerate(('pickup','placement','release','declaration'))})


def summary(log):
    need(set(log)=={'dev','transfer'} and sha(encode(log['dev'])+b'\n')==PILOT,'unverified pilot')
    b = e.bank()
    old = b.original()
    old_answers = {sha(bytes.fromhex(q['prompt']+''.join(d['rgb']))):q['reply']['choice']
                   for r in tree.parents()[1] for d,q in zip(r['row']['online']['decisions'],r['queries'],strict=True)}
    reference,_ = b.play(lambda k,text,rgb:old_answers[k])
    answers,usage = {},{}
    for split in ('dev','transfer'):
        part = log[split]
        need(e.check_gate(part['gate'])==SYNTHETIC,'changed warm controls')
        fresh = e.verify(split,part)
        need(not answers.keys() & fresh.keys(),'duplicate call')
        answers.update(fresh)
        calls = part['calls']
        usage[split] = dict(calls=len(calls),by_stage=dict(Counter(str(c['stage']) for c in calls)),
                         input_tokens=sum(c['input_tokens'] for c in calls),output_tokens=sum(c['tokens'] for c in calls),
                         local_ns=sum(c['local_ns'] for c in calls),wait_ns=sum(c['wait_ns'] for c in part['receipts']))
    rows,used = b.play(lambda k,text,rgb:answers[k])
    need(used==answers,'unreachable or missing input')
    submission = b.transcript(answers)
    result = b.score(submission)
    need(result==b.report(rows,answers),'offline recount mismatch')
    return dict(roster=e.ROSTER,ledger=sha(encode(log)+b'\n'),model=e.model.REV,usage=usage,
                selected=result,archived=old,comparison=dict(dev=agreement(reference[:8],rows[:8]),
                transfer=agreement(reference[8:],rows[8:]))),submission


def checked():
    card,sub = summary(skill.read(HERE/'receipts.json'))
    need(encode(sub)+b'\n'==skill.raw(HERE/'answers.json') and encode(card)+b'\n'==skill.raw(HERE/'card.json'),
         'published card or answers changed')
    return card


def display(card):
    print('137 | real 2B decisions, replay-backed paths; no new online episodes')
    tree.display(card['selected'])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--export',type=Path)
    args = ap.parse_args()
    if args.export:
        log = {k:skill.read(args.export/(k+'.json')) for k in ('dev','transfer')}
        report,answers = summary(log)
        tree.save(HERE/'receipts.json',log)
        tree.save(HERE/'answers.json',answers)
        tree.save(HERE/'card.json',report)
    display(checked())
