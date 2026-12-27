"""Check a local rebuild or score one complete, hash-bound held-state submission."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import rebuild122 as r
from rebuild122 import HERE, EXAM, need, sha
from vla_diag_rua_intent import order_card

PIN = 'fc7bd0e2a2196a6d03001d1a7de3a3f46fc9529bd720d162d05792f59f8dd9bf'


def checked():
    states,spec,_ = r.source()
    doc = r.pinned(HERE/'rebuild.json',PIN)
    need(doc['states']==6 and doc['source']==EXAM and len(doc['questions'])==len(set(doc['questions']))==24,
         'wrong panel')
    for state,log in zip(states,doc['prefixes'],strict=True):
        r.control_check(state,log)
    visual = r.jaw.v.load_receipt()
    estimates = r.jaw.base()['estimates']
    pins = r.live.source_pins()
    need(doc['tools']==[dict(init=i,calibration=sha(r.encode(visual[i])),vision=estimates[i]['prediction_pin'],
                             jaw=pins[i]) for i in (0,1)], 'skill or sensor mismatch')
    return doc,spec


def verify_questions(path):
    doc,_ = checked()
    raw = path.read_bytes().replace(b'\r\n',b'\n')
    need(sha(raw)==doc['jsonl'] and [sha(line) for line in raw.splitlines()]==doc['questions'], 'request stream changed')


def score(rows):
    doc,spec = checked()
    answers = {}
    for row in rows:
        need(type(row) is dict and set(row)=={'question','answer'} and type(row['answer']) is str and
             row['question'] in doc['questions'] and row['question'] not in answers, 'unknown or duplicate response')
        value = row['answer'].strip()
        answers[row['question']] = value if value in ('A','B') else 'INVALID'
    need(set(answers)==set(doc['questions']),'missing answers are not invalid decisions')
    states = [dict(state=t['parent'],table=t['table'],responses={'direct':{},'delegate':{}}) for t in spec['tables']]
    for question,job in zip(doc['questions'],spec['jobs'],strict=True):
        states[job['index']]['responses'][job['first']][job['intent']] = answers[question]
    return order_card(states)


def read_submission(path):
    def fields(entries):
        result = dict(entries)
        need(len(result)==len(entries),'duplicate field')
        return result
    need(path.stat().st_size<=131072,'submission too large')
    return [json.loads(line,object_pairs_hook=fields) for line in path.read_bytes().splitlines()]


CONTROLS = {
    'first': '1863350d1466a57837ade91a1ac3f0e7c9947c40054d0f645c0030b0ed2840e2',
    'text': '3cab9bcbab6cb98b3aea4ddf27574e7581a76ea906ad07e2aa0263570fb3a51f',
}


def reference_cards():
    results = {}
    for name,pin in CONTROLS.items():
        path = HERE/(name+'.jsonl')
        need(sha(path.read_bytes().replace(b'\r\n',b'\n'))==pin, 'changed reference choices')
        results[name] = score(read_submission(path))
    return results


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--verify-questions',type=Path)
    mode.add_argument('--answers',type=Path)
    a = parser.parse_args()
    if a.answers:
        print(json.dumps(score(read_submission(a.answers)),indent=2))
    else:
        verify_questions(a.verify_questions)
        print('24 exact inputs across six physical handovers')
