"""Closed 156 ledger. Never backfill a missing physical check or promote this to a full panel."""
from __future__ import annotations

from collections import Counter
import gzip
import json

import check156 as c
from check156 import HERE, encode, need, read, sha

VERIFIED = 'a336e4a20b3c1cca1f39ed3ae2c2be2e13716a3c4adcba7d8ebd3d38d1b4708b'
SOURCES = dict(stdout='68e0231ee5bc2be16ffce219a3360e097cd7860b15b0e0ccdbb98abda45e7ce6',
               stderr='2878c792f1e63b341be8fbf3830debc4609f03af7ad176a5e42d2d0e986aacda',
               unverified_primary_32='cfa8244f20b95d7e6b3133e91e4f04c367dd46c805ab78ab4686400310a4e82e')


def status(i):
    if i < 32:
        return 'replayed'
    if i == 32:
        return 'primary_only'
    if i < 36:
        return 'incomplete_in_warning_batch'
    return 'not_dispatched'


def summarize(rows):
    need(len(rows) == 32 and sha(encode(rows)) == VERIFIED and rows[:4] == read(HERE/'pilot.json'),
         'wrong or incomplete verified subset')
    groups = [c.quartet(k, rows[4*k:4*k+4]) for k in range(8)]
    inventory = [dict(slot=i, key=job['key'], status=status(i),
                      receipt=sha(encode(rows[i])) if i < 32 else None)
                 for i, job in enumerate(c.locked()['jobs'])]
    sets = {key:[x['group'] for x in groups if x[key]] for key in
            ('singles', 'orders', 'complete', 'target_overlap', 'warning_slots', 'candidate')}
    both = [x for x in groups if x['singles']]
    def counts(items):
        return [sum(x['scores'][j]['witness'] for x in items) for j in range(4)]
    return dict(version=c.VERSION, plan=sha(encode(c.locked())), registered=len(inventory), attempted=36,
                policy_calls=0, full_results=None, full_cost=None, inventory=inventory,
                statuses=dict(Counter(x['status'] for x in inventory)),
                stop=dict(group=8, logs=SOURCES, warning='QACC', dof=0, display_seconds=[11.538,21.242,11.538],
                          warning_to_slot=None, prior_policy_warnings=[x['slot'] for x in c.history()
                          if x['group']==8 and x['status']=='physics_warning'], resubmit=False),
                verified_only=dict(rows_sha256=VERIFIED, ticks=len(rows)*c.N, replays=len(rows),
                    matched_prefixes=len(rows)//2, workspaces=dict(Counter(x['room'] for x in groups)),
                    by_arm=counts(groups), sets=sets, groups=groups,
                    orders_given_both_singles=counts(both)[2:] if both else None,
                    candidates_without_any_negative_distance=[x['group'] for x in groups if x['candidate'] and
                        not any(z['negative'] for z in x['cabinet'].values())]))


def ledger():
    buf = gzip.decompress((HERE/'verified.json.gz').read_bytes())
    tail = json.loads(buf)
    need(encode(tail)+b'\n' == buf and len(tail) == 28, 'wrong verification archive')
    return read(HERE/'pilot.json')+tail


def check():
    report = summarize(ledger())
    need(encode(report) == encode(read(HERE/'stopped.json')), 'changed report')
    return report


def display():
    doc = check()
    kept = doc['verified_only']
    print('STOPPED. Overall result:', doc['full_results'], doc['statuses'])
    print('Verified groups only:', kept['by_arm'], kept['sets'])
    print('Orders given both singles:', kept['orders_given_both_singles'], '/', len(kept['sets']['singles']))


if __name__ == '__main__':
    display()
