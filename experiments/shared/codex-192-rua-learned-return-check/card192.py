"""Verify the 8B terminal observer. No simulator, policy, raw images or external service required."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import exam192 as exam
from exam192 import HERE, api, encode, need, read, save, sha

PILOT = '8ae2880a5e83cba4a44c4a19bddc2930fbaec9c1ed4d0140b38a158f39ecbc92'
GATE = 'e6f1130f2be0470b470d86eca4f23ae7f464cd2f74bfca67de3311c8d4421a5d'


def load():
    first = read(HERE/'first_answers.json')
    raw = gzip.decompress((HERE/'other_answers.json.gz').read_bytes())
    other = json.loads(raw)
    need(raw==encode(other)+b'\n', 'noncanonical answers')
    return first,other


def recount(first,other):
    need(sha(encode(first))==PILOT and exam.verify('pilot',first)==exam.verify('rest',other)==GATE,
         'different pilot or response layer')
    _,qs = exam.frozen()
    rows = first['rows']+other['rows']
    scores = exam.score(rows)
    calls = first['calls']+other['calls']
    need(len(calls)==len(rows)==len(qs)==122 and scores['unique_gray']==26 and scores['all']['pairs']==24,
         'question inventory')
    return dict(schema=api.VERSION,roster=first['roster'],pilot=PILOT,other=sha(encode(other)),gate=GATE,
                pairs=24,starts=23,terminal_view_pairs=48,question_counts=dict(real=96,gray=26),
                new_physical_trials=0,worker_ns=sum(c['local_ns'] for c in calls),
                host_wait_ns=sum(r['wait_ns'] for r in rows),input_tokens=sum(c['input_tokens'] for c in calls),
                output_tokens=sum(c['tokens'] for c in calls),scores=scores)


def check(write=False,export=None):
    a,b = load()
    doc = recount(a,b)
    path = HERE/'card.json'
    if write:
        save(path,doc)
    need(encode(read(path))==encode(doc),'score drift')
    if export:
        save(export,a['rows']+b['rows'])
    return doc


def display(doc):
    scores = doc['scores']
    print('192 | supplied terminal views | queries',scores['questions'],'gray',scores['unique_gray'],
          'invalid',scores['unique_invalid'],'new robot trials',doc['new_physical_trials'])
    for group,summary in [('all',scores['all']),('matched origin',scores['groups']['matched_origin'])]:
        print(group,'| both physical outcomes in both orders',summary['correct_both_orders'],'of',summary['pairs'],
              '| constant',summary['constant_all'],'| valid order changes',summary['order_switches'])
        for order,item in summary['orders'].items():
            print(order,'| accepted successes',item['accepted_success'],'| false accepts',item['false_accept'],
                  '| accepted positive and rejected negative',item['correct_pair'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write',action='store_true')
    parser.add_argument('--export',type=Path)
    doc = check(**vars(parser.parse_args()))
    print(sha(encode(doc)))
    display(doc)
