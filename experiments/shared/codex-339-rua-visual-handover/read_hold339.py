"""Recount a paired proprioception hold without trusting reported endpoint totals.

Private observations are not reproducible from commitments. This reader checks
public packet relations, delivery offsets, actions, replay and scoring. The
acquisition also reconstructs every observed packet against the private tape.
"""
import argparse
from functools import lru_cache
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import read339 as clean
from read339 import (HERE, TAGS, ARMS, oc, encode, pin, valid, require, load, read,
                     compare, outcome, old)

CLEAN = '98892e435af22cd768385181aff6adc8c77e6dc7b328718af55655a617c6f5de'
SCHEMA = 'atlas-handback-hold-y-v1'
HOLDS = {1: (150,), 2: (150, 160)}


@lru_cache(maxsize=1)
def reference():
    doc = load(HERE/'physical.json.gz')
    report = clean.verify(doc, CLEAN)
    require(encode(report) == encode(read(HERE/'card.json')), 'wrong clean audit')
    return {r['id']: r for r in doc['trials']}, report['trials']


def tickets():
    raw = clean.tickets()
    jobs = []
    used = {j['key'] for j in raw + old.tickets()}
    for n in (1, 2):
        for src in raw:
            reg = src['registration'].copy()
            # Same actors and instruction; the observation condition changes trial identity.
            reg['start'] = pin([SCHEMA, CLEAN, reg['start'], 'eef-y', 140, HOLDS[n]])
            key = oc.trial_key(reg, src['arm'])
            require(key not in used, 'duplicate physical trial')
            used.add(key)
            jobs.append(dict(id=src['id']+str(n), arm=src['arm'], key=key, registration=reg,
                             count=n, clean_key=src['key']))
    return jobs


def delivered(dy, count):
    require(type(count) is int and count in HOLDS and type(dy) is list and len(dy) == 7 and
            all(type(d) is float and math.isfinite(d) for d in dy) and dy[0] == 0, 'bad sensor series')
    return [0. if 1 <= i <= count else value for i, value in enumerate(dy)]


def validate_sensor(trial, sensor, n):
    require(type(sensor) is dict and set(sensor) == {'source_ticks','live','measured_dy'}, 'sensor columns')
    source = [140 if t in HOLDS[n] else t for t in range(0, 280, 10)]
    dy, live = sensor['measured_dy'], sensor['live']
    require(encode(source) == encode(sensor['source_ticks']) and
            encode(delivered(dy, n)) == encode(trial['dy']) and type(live) is list and len(live) == 28 and
            all(map(valid, live)), 'incorrect age, delivery, or packet count')
    for i, r in enumerate(trial['wire']['rows']):
        t = r['tick']
        changed = t in HOLDS[n] and dy[i-14] != 0.
        require((r['packet'] != live[i]) == changed, 'unchanged hold or unplanned packet edit')
    return dict(held_at=list(HOLDS[n]), max_age_s=n/2, measured_dy_mm=[v*1000 for v in dy],
                delivered_dy_mm=[v*1000 for v in trial['dy']])


def inspect(job, record):
    require(set(record) == {'trial','sensor'}, 'wrong row type')
    r = record['trial']
    score = clean.inspect(job, r)
    return dict(**score, **validate_sensor(r, record['sensor'], job['count']),
                first_direct_writer=next((k['tick'] for k in r['wire']['rows'] if k['writer']=='direct'), None))


def differences(a, b):
    require(len(a) == len(b) == 280, 'incomplete trajectory')
    changes = [i for i,(x,y) in enumerate(zip(a,b,strict=True)) if x != y]
    return dict(first=changes[0] if changes else None, ticks=len(changes))


def between(left, right):
    """Across treatments, compare *live* packets, not necessarily delivered packets."""
    def streams(row):
        calls = row['trial']['wire']['rows']
        return (calls, [q['writer'] for q in calls for _ in range(10)],
                [x for q in calls for x in q['applied']], row['trial']['online']['state_trace'])
    a, wa, ca, sa = streams(left)
    b, wb, cb, sb = streams(right)
    require(left['trial']['id'][:3] == right['trial']['id'][:3] and
            left['trial']['start'] == right['trial']['start'] and left['trial']['choice'] == right['trial']['choice'],
            'different request, arm, start, or route')
    commands = differences(ca, cb)
    stop = commands['first'] if commands['first'] is not None else 280
    require(sa[:stop] == sb[:stop], 'earlier physical drift')
    if stop == 280:
        require(all(encode(left['trial'][field]) == encode(right['trial'][field])
                    for field in ('online','events')), 'same commands, inconsistent physics')
    for i,(x,y) in enumerate(zip(a,b,strict=True)):
        t = i * 10
        if t > stop:
            break
        u,v = left['sensor'],right['sensor']
        require(u['live'][i] == v['live'][i], 'different live packet before different command')
        if 140 <= t <= 200:
            require(u['measured_dy'][i-14] == v['measured_dy'][i-14], 'feedback before divergence')
        if u['source_ticks'][i] == v['source_ticks'][i]:
            require(x['packet'] == y['packet'], 'same source and history must agree')
        # The two actors are stateful; identical current bytes alone need not imply identical proposals.
        if u['source_ticks'][:i+1] == v['source_ticks'][:i+1]:
            require(all(x[k] == y[k] for k in ('upper','skill','delegate','writer','applied')),
                    'unexpected divergence on shared history')
    return dict(writer=differences(wa,wb), command=commands, state=differences(sa,sb))


def rate(num, den):
    return dict(count=num, eligible=den, fraction=num/den if den else None)


def tally(status):
    counts = {k:status.count(k) for k in ('gain','loss','both_pass','both_fail')}
    require(sum(counts.values()) == len(status) == 4, 'incorrect pair count')
    return dict(**counts, rescue=rate(counts['gain'],counts['both_fail']+counts['gain']),
                harm=rate(counts['loss'],counts['both_pass']+counts['loss']))


def analyze(rows, scores, prev, baseline):
    trials = {k:r['trial'] for k,r in rows.items()}
    pairs = {}
    for k in trials:
        a,b = baseline[k],scores[k]
        pairs[k] = dict(**between(prev[k],rows[k]), **{m:outcome(a[m],b[m])
                        for m in ('strict','tolerant','first_pass','other_goal')})
    relative = {arm:tally([pairs[t+arm]['strict'] for t in TAGS]) for arm in ARMS}
    before = [t for t in TAGS if outcome(baseline[t+'B']['strict'],baseline[t+'D']['strict'])=='gain']
    after = [t for t in TAGS if outcome(scores[t+'B']['strict'],scores[t+'D']['strict'])=='gain']
    retained = [t for t in before if t in after]
    return dict(clean_to_hold=pairs, strict_by_arm=relative,
                fixed_to_takeover_gains=dict(clean=before, held=after, retained=retained,
                                             retention=rate(len(retained),len(before))),
                trials=scores, **old.summarize(trials,scores))


def verify(doc, seal):
    jobs = tickets()
    require(valid(seal) and pin(doc) == seal and set(doc) == {'schema','clean','jobs','trials'} and
            doc['schema'] == SCHEMA and doc['clean'] == CLEAN and doc['jobs'] == pin(jobs) and
            type(doc['trials']) is list and len(doc['trials']) == len(jobs) == 32, 'wrong or incomplete cohort')
    clean_rows, baseline = reference()
    prev = {k:dict(trial=r, sensor=dict(live=[c['packet'] for c in r['wire']['rows']],
            source_ticks=list(range(0,280,10)), measured_dy=r['dy'])) for k,r in clean_rows.items()}
    summaries = {}
    for n in (1,2):
        rows, scores = {}, {}
        for j,r in zip(jobs,doc['trials'],strict=True):
            if j['count'] == n:
                k = j['id'][:3]
                scores[k] = inspect(j,r)
                rows[k] = r
        for t in TAGS:
            sub = [j for j in jobs if j['count']==n and j['id'][:2]==t]
            reg = sub[0]['registration']
            quartet = dict(registration=reg, arms=[rows[j['id'][:3]]['trial']['wire'] for j in sub])
            oc.verify(quartet,pin(reg),pin(quartet))
            for x in ARMS:
                for y in ARMS:
                    if x < y:
                        compare(rows[t+x]['trial'],rows[t+y]['trial'])
                        a,b = rows[t+x],rows[t+y]
                        stop = differences(a['trial']['online']['state_trace'], b['trial']['online']['state_trace'])['first']
                        limit = 28 if stop is None else stop//10+1
                        require(a['sensor']['live'][:limit]==b['sensor']['live'][:limit], 'different raw prefix')
        summaries[str(n)] = analyze(rows,scores,prev,baseline)
        if n == 1:
            short = rows
        else:
            dose = {k:between(short[k],rows[k]) for k in rows}
    return dict(schema=SCHEMA, seal=seal, clean=CLEAN, jobs=pin(jobs), starts=2, requests=4,
                new_replay_pairs=32, reused_pairs=16, holds=summaries, short_to_long=dose, participant_score=None)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('document', type=Path)
    cli.add_argument('--seal', required=True)
    cli.add_argument('--verify', type=Path)
    args = cli.parse_args()
    report = verify(load(args.document), args.seal)
    if args.verify:
        require(encode(report) == encode(read(args.verify)), 'different report')
    print(encode(report).decode())
