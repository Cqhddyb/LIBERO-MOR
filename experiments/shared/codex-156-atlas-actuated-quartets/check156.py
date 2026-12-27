"""Verify actual drawer and stove movements in four separate resets per fixed start."""
from __future__ import annotations

import argparse
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'codex-155-atlas-fixture-commissioning'))
import audit155 as calibration
from audit155 import art, dev, encode, need, r, read, sha
from run155 import g, geom, metrics, save

VERSION = 'atlas-actuated-quartets-v1'
ADMISSION = 'de42177b79e21fece8fbcb24f002748d1b8f9838dbbcf4cb33213b527678ffac'
STOPPED = '56227c6a6e21a0fa52265d0f8edded037475b0e71e575087863b5ab6e44d2189'
CONTROL = {'open_top':'v1', 'close_top':'v1', 'on':'v1', 'off':'v1', 'close_middle':'v2',
           'close_bottom':'v3', 'open_middle':'v4', 'open_bottom':'v4'}
PART = r.motion.N
N = PART*2


@lru_cache(None)
def admission():
    doc = geom.verify(geom.HERE/'admission.json')
    need(sha(encode(doc)) == ADMISSION and doc['groups'] == list(range(12)), 'wrong reset panel')
    return doc


@lru_cache(None)
def history():
    ledger = read(HERE.parent/'codex-145-atlas-ordered-policy'/'stopped.json')
    need(sha(encode(ledger)) == STOPPED, 'policy history changed')
    return ledger['inventory']


def schedule():
    need(calibration.audit()[1] == CONTROL and N == g.BUDGET == 560, 'control choice changed')
    prev = {item['key'] for item in history()}
    variants = {v:r.controller(v) for v in calibration.PINS}
    contract = dict(version=VERSION, calibration=calibration.PINS, variants=variants, controls=CONTROL,
                    admission=ADMISSION, warnings=STOPPED, part=PART, horizon=N, hz=20)
    prefix = sha(encode(contract))
    jobs = []
    for i, source in enumerate(geom.locked()['jobs']):
        ref = admission()['rows'][i//4]['cpu']['handover'][i%4]
        need(source['slot'] == i and source['request_id'] == ref['state']['request_id'], 'wrong handover')
        job = dict(slot=i, group=i//4, request=source['request_id'], actions=source['actions'],
                   bddl=source['bddl_sha256'], seed=source['seed'], reset=sha(encode(ref)))
        jobs.append(dict(job, key=sha(encode([prefix, job]))))
    keys = {item['key'] for item in jobs}
    need(len(keys) == len(jobs) == 48 and keys.isdisjoint(prev), 'overlapping dispatch')
    return dict(contract, jobs=jobs)


@lru_cache(None)
def locked():
    doc = read(HERE/'plan.json')
    need(encode(doc) == encode(schedule()), 'changed active plan')
    return doc


def trial(i):
    need(type(i) is int and 0 <= i < 48, 'unknown slot')
    s, pair = geom.panels()[i//4]
    ops = g.requests(pair)[i%4]
    job = locked()['jobs'][i]
    need(tuple(job['actions']) == ops and s.compile(ops)[0]['request_id'] == job['request'], 'order drift')
    return s, pair, ops, job


def phases(pair, ops, data):
    """Require a clean hand-back, not just two true goal bits at the end."""
    score = r.recount(pair, ops, data, N)
    events = data['events']
    truth = events['truth']
    first = metrics.temporal(pair, (ops[0],), truth[:PART], horizon=PART)
    boundary = first['terminal'] and data['clear'][PART-10:PART] == '1'*10
    delay = None
    if len(ops) == 2:
        second = ops[1]
        end = score['task']['first_stable'][second]
        mask = 1 << art.axis(second)
        delay = (end is not None and end >= PART+3 and
                 any(int(bit, 32) & mask for bit in events['contact'][PART:end-2]))
    return dict(terminal=score['task']['terminal'], order=score['task']['order'],
                milestone=score['task']['first_stable'], boundary=boundary, second_in_window=delay,
                contact_by_onset=score['contact_by_onset'], withdrawn=score['withdrew'],
                disturbed=score['task']['disturbed'], minimal=score['bystander_minimal'],
                basic=score['witness'], witness=score['witness'] and boundary and delay is not False)


def check(i, row):
    _, pair, ops, job = trial(i)
    need(set(row) == {'key', 'body', 'replay'} and row['key'] == job['key'], 'wrong execution key')
    body = row['body']
    need(set(body) == {'motion', 'prefix', 'marks', 'internal'} and g.digest(body['marks']) and
         row['replay'] == sha(encode([row['key'], body])), 'unverified replay')
    prefix = body['prefix']
    need(set(prefix) == {'commands', 'states', 'joints'} and all(g.digest(k) for k in prefix.values()), 'prefix hashes')
    return phases(pair, ops, body['motion'])


def shared(body):
    motion = body['motion']
    return encode([body['prefix'], motion['events']['contact'][:PART],
                   motion['events']['truth'][:PART], motion['clear'][:PART]])


def quartet(k, rows):
    need(type(k) is int and 0 <= k < 12 and len(rows) == 4, 'incomplete quartet')
    scores = [check(4*k+i, row) for i, row in enumerate(rows)]
    s, pair = geom.panels()[k]
    bodies = [row['body'] for row in rows]
    need(len({encode([b['marks'], b['internal']]) for b in bodies}) == 1, 'initial collision geometry changed')
    for n in (0, 1):
        need(shared(bodies[n]) == shared(bodies[n+2]), 'unequal first skill')
    edges = bodies[0]['internal']
    cabinet = {key:calibration.separation(edges, j) for j, key in enumerate(art.LEVELS)}
    target = art.LEVELS[art.axis(pair[0])]
    incident = [item['slot'] for item in history()[4*k:4*k+4] if item['status'] == 'physics_warning']
    complete = all(x['witness'] for x in scores)
    return dict(group=k, room=s.scene.room, operations=list(pair), scores=scores, cabinet=cabinet,
                target_overlap=cabinet[target]['negative'] > 0, warning_slots=incident,
                singles=all(x['witness'] for x in scores[:2]), orders=all(x['witness'] for x in scores[2:]),
                complete=complete, candidate=complete and not incident and not cabinet[target]['negative'])


def report(rows, *, pilot=False):
    need(len(rows) == (4 if pilot else 48), 'incomplete results')
    groups = [quartet(i, rows[i*4:i*4+4]) for i in range(len(rows)//4)]
    if not pilot:
        need(encode(rows[:4]) == encode(read(HERE/'pilot.json')), 'pilot substitution')
    return dict(version=VERSION, plan=sha(encode(locked())), rows_sha256=sha(encode(rows)), groups=groups,
                n=len(rows), ticks=N*len(rows), replays=len(rows), matched_prefixes=len(rows)//2,
                by_arm=[sum(x['scores'][j]['witness'] for x in groups) for j in range(4)],
                sets={key:[x['group'] for x in groups if x[key]] for key in
                      ('singles','orders','complete','target_overlap','warning_slots','candidate')}, policy_calls=0)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--freeze', action='store_true')
    ap.add_argument('--pilot', action='store_true')
    args = ap.parse_args()
    if args.freeze:
        save(HERE/'plan.json', schedule())
        print(sha(encode(locked())))
    else:
        rows = read(HERE/'pilot.json')
        if not args.pilot:
            rows.extend(read(HERE/'rest.json'))
        doc = report(rows, pilot=args.pilot)
        print(doc['rows_sha256'], doc['by_arm'], doc['sets'])
