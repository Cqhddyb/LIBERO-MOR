"""Check simultaneous vs sequential Open Control hosts, not task success or speedup.

Same-clock trusted acquisition only. The one-read sidecars and both process
replies must be measured separately on every run, including the serial controls.
"""
import argparse
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'experiments/shared/codex-333-rua-open-control'))
import one_read333 as one
from one_read333 import oc, pc, pin, require, valid
from readbacks333 import load

SCHEMA = 'open-host-parallel-v1'
MODES = ('serial', 'parallel')


def registration(lane, mode, plan):
    # Condition is part of the host run, not the physical state or the actor's input.
    start = pin([SCHEMA, lane['anchor'], mode])
    return oc.plan(lane['index'], start, lane['text'], plan['upper'], plan['skill'])


def jobs(plan):
    require(set(plan) == {'schema','upper','skill','arm','lanes','code'} and
            plan['schema'] == SCHEMA and plan['arm'] in oc.ARMS and valid(plan['code']) and
            type(plan['lanes']) is list and 2 <= len(plan['lanes']) <= 16, 'invalid parallel design')
    anchors, keys, out = set(), set(), []
    for mode in MODES:
        for i, lane in enumerate(plan['lanes']):
            require(set(lane) == {'index','anchor','end','text'} and lane['index'] == i and
                    valid(lane['anchor']) and valid(lane['end']), 'bad reset or index')
            if mode == 'serial':
                require(lane['anchor'] not in anchors, 'duplicate anchor')
                anchors.add(lane['anchor'])
            reg = registration(lane, mode, plan)
            key = oc.trial_key(reg, plan['arm'])
            require(key not in keys, 'reused job')
            keys.add(key)
            out.append(dict(mode=mode, lane=i, reg=reg, key=key))
    return out


def check_run(plan, job, run):
    lane = plan['lanes'][job['lane']]
    require(set(run) == {'key','nonce','wire','record','spans'} and run['key'] == job['key'] and
            run['wire']['key'] == job['key'] and valid(run['nonce']), 'wrong lane or run')
    episode = pin([run['key'],run['nonce']])
    record, wire = run['record'], run['wire']
    metrics = one.check_arm(job['reg'], wire, record, episode)
    arm = oc.audit_arm(job['reg'], wire)
    obs = record['delivered']['observations']
    require(record['states'][0] == lane['end'] and
            all(o['instruction'] == sha256(lane['text'].encode()).hexdigest() for o in obs), 'wrong reset or text')
    spans = run['spans']
    require(type(spans) is list and len(spans) == len(wire['rows']), 'missing phase times')
    last = -1
    for s, q in zip(spans, wire['rows'], strict=True):
        require(type(s) is list and len(s) == 2 and all(type(x) is int for x in s) and
                last <= s[0] < s[1] and s[1]-s[0] >= q['ns']['upper_wait'] + q['ns']['skill_wait'],
                'invalid or overlapping capture-to-step interval')
        last = s[1]
    require(last-spans[0][0] <= metrics['wall_ns'], 'activity outside control duration')
    return dict(**metrics, dispatch_ns=arm['inside_wall_ns']['dispatch'], other_ns=wire['other_ns'],
                takeovers=arm['accepted_takeovers'], distinct_takeovers=arm['takeovers_with_distinct_commands'])


def overlap(serial, parallel):
    require(all(a['spans'][-1][1] <= b['spans'][0][0] for a,b in zip(serial,serial[1:])) and
            serial[-1]['spans'][-1][1] <= min(b['spans'][0][0] for b in parallel), 'serial controls overlap')
    start = max(r['spans'][0][0] for r in parallel)
    end = min(r['spans'][-1][1] for r in parallel)
    counts = [sum(start <= a and b <= end for a,b in r['spans']) for r in parallel]
    return dict(common_ns=max(0,end-start), whole_blocks=counts, concurrent=all(counts))


def compare(left, right):
    """Do not label measurements after the first differing move as equal-history."""
    a,b = left['wire'],right['wire']
    x,y = (r['record'] for r in (left,right))
    pair = list(zip(a['rows'],b['rows'],strict=True))
    first = next((i*oc.CHUNK+j for i,(p,q) in enumerate(pair) for j,(v,w) in
                  enumerate(zip(p['applied'],q['applied'],strict=True)) if v!=w), oc.TICKS)
    mismatches = [i for i,(u,v) in enumerate(zip(x['states'], y['states'], strict=True)) if i<=first and u!=v]
    issues = []
    for i, (p,q) in enumerate(pair):
        if p['tick'] > first:
            break
        delta = pc.changed(p['packet'],q['packet'],x['delivered']['observations'][i],y['delivered']['observations'][i])
        fields = [name for name in ('delegate','writer','upper','skill') if p[name] != q[name]]
        if delta or fields:
            issues.append(dict(tick=p['tick'],channels=delta,decisions=fields))
    same = a['grants'] == b['grants']
    return dict(shared_ticks=first, states_compared=first+1, unequal_states=mismatches,
                inputs_compared=min(len(pair),first//oc.CHUNK+1), differences=issues, same_returns=same,
                equal=(first==oc.TICKS and same and not mismatches and not issues))


def indistinguishable(rows):
    """Same-index swaps of identical bytes leave no observable trace. No packet is actually replaced."""
    counts = dict.fromkeys((*pc.FIELDS,'packet'), 0)
    n = 0
    for a,b in combinations(rows,2):
        streams = (r['record']['delivered']['observations'] for r in (a,b))
        for x,y in zip(*streams,strict=True):
            n += 1
            for field in pc.FIELDS:
                counts[field] += int(x[field]==y[field])
            counts['packet'] += int(x==y)
    return dict(pairs=n,equal=counts)


def verify(plan, expected, doc, seal):
    require(pin(plan)==expected and set(doc)=={'plan','runs'} and doc['plan']==expected and pin(doc)==seal,
            'input commitment changed')
    roster, rows = jobs(plan), doc['runs']
    n = len(plan['lanes'])
    require(type(rows) is list and len(rows)==2*n and len({r['nonce'] for r in rows})==2*n,
            'missing or reused episode')
    metrics = [check_run(plan,j,r) for j,r in zip(roster,rows,strict=True)]
    serial,parallel = rows[:n],rows[n:]
    shared = overlap(serial, parallel)
    pairs = [compare(x,y) for x,y in zip(serial,parallel,strict=True)]
    costs = {name:dict(runs=block, sums={field:sum(row[field] for row in block) for field in block[0]})
             for name,block in zip(MODES,(metrics[:n],metrics[n:]),strict=True)}
    return dict(schema=SCHEMA,plan=expected,seal=seal,timing=shared,comparison=pairs,accounting=costs,
                indistinguishable={k:indistinguishable(rows) for k,rows in zip(MODES,(serial,parallel))},
                matched=(shared['concurrent'] and all(p['equal'] for p in pairs)),score=None)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('plan',type=Path)
    cli.add_argument('evidence',type=Path)
    cli.add_argument('--pin',required=True)
    cli.add_argument('--seal',required=True)
    cli.add_argument('--check',type=Path)
    args = cli.parse_args()
    card = verify(oc.read(args.plan),args.pin,load(args.evidence),args.seal)
    if args.check:
        require(oc.encode(card)==oc.encode(oc.read(args.check)), 'changed card')
    print(oc.encode(card).decode('ascii'))
