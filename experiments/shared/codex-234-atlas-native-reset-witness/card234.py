"""Recount the new privileged controls, never backfilling from a different initial state."""
import argparse
from collections import Counter, defaultdict
import gzip
import json

import independent234 as independent
import plan234 as plan
import run234 as run
from run234 import HERE, encode, need, save, sha


def read_part(n):
    if n == 0:
        raw = (HERE / 'pilot.json').read_bytes().replace(b'\r\n', b'\n')
    else:
        raw = gzip.decompress((HERE / f'shard{n}.json.gz').read_bytes())
    rows = json.loads(raw)
    need(encode(rows) + b'\n' == raw, 'noncanonical input')
    return rows


def load(batches):
    need(1 <= len(batches) <= len(run.SIZES) and batches[0] == independent.PILOT, 'invalid chain')
    rows = {}
    for n, pin in enumerate(batches):
        docs = read_part(n)
        need(run.verify_part(n, docs) == pin, 'independent digest mismatch')
        for i, d in zip(run.ids(n), docs, strict=True):
            need(i not in rows, 'repeated control')
            rows[i] = d
    return rows


def details(i, r):
    c = run.inspect(i, r)
    return dict(**c, no_follow_up=1-c['followed'], failed_follow_up=c['followed']-c['strict20'],
                strict20_then_not_strict=c['strict20']*(1-c['strict']),
                terminal_contact=int(r['physical']['contact']))


def summarize(rows, groups, reference):
    need(set(rows) == set(groups) == set(range(330)), 'missing or repeated requests')
    counts = {k:defaultdict(Counter) for k in ('workspace','assignment','source','scene')}
    pairs = defaultdict(Counter)
    total = Counter()
    scores = []
    successful = set()
    both_goals = set()
    for i in range(330):
        j = run.job(i)
        arena = run.bank.SCENES[j['scene']].arena
        score = details(i, rows[i])
        scores.append(score)
        total.update(score)
        for axis, name in [('workspace',arena), ('assignment',j['goal']),
                           ('source',groups[i]), ('scene',j['scene'])]:
            counts[axis][name].update(score)
        if score['witnessed']:
            successful.add(j['semantic'])
        if i % 2:
            prev = run.job(i-1)
            need(prev['start'] == j['start'] and prev['goal'] != j['goal'] and
                 groups[i-1] == groups[i], 'broken start pair')
            n = scores[i-1]['witnessed'] + score['witnessed']
            for key in (arena, 'total'):
                pairs[key].update(starts=1, requests=2, witnessed=n, both=int(n==2),
                                  one=int(n==1), none=int(n==0))
            if n == 2:
                both_goals.update((prev['semantic'], j['semantic']))
    missing = [i for i,s in enumerate(scores) if not s['witnessed']]
    cross = dict(pairs=dict(pairs), unconfirmed=missing, exact_of_410=80+total['witnessed'])
    need(encode(cross) == encode(reference), 'independent recount mismatch')
    need(total['n']==330 and pairs['total']['starts']==165 and len(counts['scene'])==165 and
         {g:c['n'] for g,c in counts['source'].items()} == {'first':178,'next':152}, 'unexpected population')
    return dict(**cross, total=total, by_axis=counts, semantics=len({run.job(i)['semantic'] for i in rows}),
                witnessed_semantics=len(successful), both_directions_semantics=len(both_goals),
                previously_matched_low=80, control_ticks=330*run.w.STEPS, replay_ticks=330*run.w.STEPS)


def card():
    need(encode(plan.schedule()) == encode(run.locked()), 'changed native commitments')
    independent_doc = independent.audit()
    rows = load(independent_doc['batches'])
    need(len(rows)==independent_doc['verified'] and (len(rows)==330)==(independent_doc['summary'] is not None),
         'inconsistent verification status')
    result = dict(schema='atlas-native-reset-witness-card-v1', privileged=True, policy_calls=0,
                  parent=plan.SOURCE, plan=run.PLAN, batches=independent_doc['batches'], registered=330,
                  verified=len(rows), summary=None)
    if len(rows)==330:
        ledger = plan.native.published('full')[1]
        sources = {r['request']:r['group'] for r in ledger if r['group'] in ('first','next')}
        groups = {i:sources[run.job(i)['request']] for i in rows}
        result['summary'] = summarize(rows, groups, independent_doc['summary'])
    return result


def publish(result, path, write=False):
    if write:
        need(result['summary'] is not None and result['verified']==330, 'refuse incomplete result')
        save(path, result)
    if path.exists():
        need(path.read_bytes().replace(b'\r\n',b'\n') == encode(result)+b'\n', 'published result mismatch')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true', help='create once, after full independent verification')
    args = parser.parse_args()
    doc = card()
    publish(doc, HERE/'card.json', args.write)
    print(sha(encode(doc)), doc['verified'], 'verified')
    print(json.dumps(None if doc['summary'] is None else {k:v for k,v in doc['summary'].items() if k!='by_axis'},
                     sort_keys=True))
