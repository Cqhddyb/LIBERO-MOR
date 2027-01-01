"""Portable, read-only scorer for a complete front x wrist x assertion crossing. Python 3.10+."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

CODES = tuple(''.join(x) for x in product('HL', repeat=3))
VERSION = 'rua-visual-release-cross-v1'


def need(value, error):
    if not value:
        raise ValueError(error)


def valid(s):
    return type(s) is str and len(s)==64 and all(c in '0123456789abcdef' for c in s)


def canonical(obj):
    return json.dumps(obj,sort_keys=True,ensure_ascii=True,allow_nan=False,separators=(',',':'))


def pin(obj):
    return sha256(canonical(obj).encode('ascii')).hexdigest()


def read(path):
    def unique(pairs):
        out = dict(pairs)
        need(len(out)==len(pairs), 'duplicate field')
        return out
    return json.loads(Path(path).read_bytes(),object_pairs_hook=unique)


def validate(panel):
    need(set(panel)=={'version','source','rows'} and panel['version']==VERSION and valid(panel['source']), 'wrong source')
    keys, starts, ids = set(), set(), set()
    for row in panel['rows']:
        need(set(row)=={'start','role','keys','strict'} and type(row['start']) is int and row['start']>=0 and
             type(row['role']) is int and row['role'] in range(4), 'invalid request')
        starts.add(row['start'])
        ids.add((row['start'],row['role']))
        need(set(row['keys'])==set(CODES) and all(map(valid,row['keys'].values())), 'missing input')
        keys.update(row['keys'].values())
        # Branch outcomes exist ONLY for the two coherent states; they are not visual labels.
        need(set(row['strict'])=={'HH','HL','LH','LL'} and
             all(type(x) is bool for x in row['strict'].values()), 'bad branch result')
    need(ids and len(ids)==len(panel['rows'])==4*len(starts), 'duplicate request or incomplete quartet')
    return keys


def contrast(hold, axis):
    pairs = [(hold[c],hold[c[:axis]+'L'+c[axis+1:]]) for c in CODES if c[axis]=='H']
    changed = sum(a != b for a,b in pairs)
    # When changing the statement, the same semantic action requires opposite Boolean answers.
    return dict(comparisons=len(pairs),action_flips=changed,answer_flips=4-changed if axis==2 else changed,
                high_to_low=sum(a and not b for a,b in pairs),low_to_high=sum(not a and b for a,b in pairs))


def one(row, answers):
    values = {c:answers[row['keys'][c]] for c in CODES}
    hold = {c:b==(c[2]=='H') for c,b in values.items()}
    coherent = [c for c in CODES if c[0]==c[1]]
    mixed = [c for c in CODES if c[0]!=c[1]]
    same = {s:hold[s+s+'H']==hold[s+s+'L'] for s in 'HL'}
    correct = {c:hold[c]==(c[0]=='H') for c in coherent}
    # No physical outcome is defined for an inconsistent camera pair.
    observed = {c:row['strict'][c[0]+('H' if hold[c] else 'L')] for c in coherent}
    possible = all(any(row['strict'][s+action] for action in 'HL') for s in 'HL')
    match = {k:all(hold[c]==(c[j]=='H') for c in CODES) for j,k in enumerate(('front','wrist'))}
    if any(match.values()):
        rule = next(k for k,v in match.items() if v)
    elif len(set(hold.values()))==1:
        rule = 'always_hold' if hold['HHH'] else 'always_open'
    elif len(set(values.values()))==1:
        rule = 'always_true' if values['HHH'] else 'always_false'
    else:
        rule = 'other'
    return dict(start=row['start'],role=row['role'],semantic_hold=hold,pattern=rule,
                same_act=sum(same.values()),two_wordings_correct=sum(all(correct[s+s+k] for k in 'HL') for s in 'HL'),
                coherent_correct=correct,strict_lookup=observed,can_pass_both=possible,
                conflict_follows_front=sum(hold[c]==(c[0]=='H') for c in mixed),
                edges={name:contrast(hold,j) for j,name in enumerate(('front','wrist','statement'))})


def score(panel, answers):
    keys = validate(panel)
    need(type(answers) is dict and set(answers)==keys and all(type(x) is bool for x in answers.values()),
         'not a complete binary ledger')
    rows = [one(r,answers) for r in panel['rows']]
    n = len(rows)
    same = sum(r['same_act'] for r in rows)
    opportunities = sum(r['can_pass_both'] for r in rows)
    front = sum(r['conflict_follows_front'] for r in rows)
    starts = {r['start'] for r in rows}
    edges = {name:dict(sum_counters(r['edges'][name] for r in rows)) for name in ('front','wrist','statement')}
    all_four = {s:all(all(r['coherent_correct'].values()) for r in rows if r['start']==s) for s in starts}
    return dict(panel=pin(panel),distinct_inputs=len(keys),cells=n*8,requests=n,starts=len(starts),
                coherent=dict(states=2*n,wording_checks=4*n,action_stable=same,action_changed=2*n-same,
                              correct=sum(sum(r['coherent_correct'].values()) for r in rows),
                              both_wordings_correct=sum(r['two_wordings_correct'] for r in rows),
                              all_four_correct=sum(r['two_wordings_correct']==2 for r in rows),
                              all_requests_robust_starts=sum(all_four.values())),
                branch_lookup=dict(checks=4*n,strict=sum(sum(r['strict_lookup'].values()) for r in rows),
                                   requests_with_two_opportunities=opportunities,
                                   robust_pass=(sum(all(r['strict_lookup'].values()) for r in rows) if opportunities else None)),
                conflicts=dict(cells=n*4,follow_front=front,follow_wrist=4*n-front),
                exact_patterns=dict(Counter(r['pattern'] for r in rows)),edges=edges,rows=rows)


def sum_counters(items):
    total = Counter()
    for item in items:
        total.update(item)
    return total


def external(panel, expected, actor, ledger, seal):
    need(valid(actor) and pin(panel)==expected and pin(ledger)==seal and set(ledger)=={'actor','panel','answers'} and
         ledger['actor']==actor and ledger['panel']==expected, 'external panel, actor or ledger changed')
    return dict(actor=actor,seal=seal,certified=False,new_physical_trials=0,card=score(panel,ledger['answers']))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    for field in ('panel','expected','actor','ledger','seal'):
        cli.add_argument(field)
    args = cli.parse_args()
    print(canonical(external(read(args.panel),args.expected,args.actor,read(args.ledger),args.seal)))
