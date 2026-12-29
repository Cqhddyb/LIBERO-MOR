"""Training-only contract. No scores, simulation, validation or GPU imports."""
from __future__ import annotations

from functools import lru_cache
from statistics import mean
import math

from design255 import HERE, read, require, encode, digest, positions, p, PARENT, action_proof
from independent255 import PIN

VERSION = 'execution-aligned-training-v1'
WINDOW = 10


@lru_cache(None)
def design():
    doc = read(HERE/'design.json')
    require(digest(doc) == PIN and doc['commands'] == action_proof(read(HERE/'commands.json')) and
            doc['parent'] == PARENT and doc['score'] is None, 'unknown design')
    return doc


def identity(h):
    require(type(h) is int and h in range(3), 'unknown adaptation')
    spec = design()['arms'][h]
    q = p.spec(h)
    stream = positions(h)
    require(spec['inputs'] == digest(q) and spec['controls'] == p.controls(h) and
            spec['planned_schedule'] == digest(stream) and
            p.SEED == 61521 and (p.STEPS, p.MICRO, p.ACCUM, p.CHUNK) == (300,8,2,50), 'arm drift')
    return dict(q['identity'], version=VERSION, design=PIN, schedule=digest(stream),
                objective='first-10-native-32-fixed-denominator', fit_objective='original-full-chunk')


def pilot(h):
    # Include original images, both switching contexts, and a truncated tail in one microbatch.
    first = p.positions(h)[:8]
    return [[i,t] for (i,_), t in zip(first,[0,60,180,230,230,180,60,0],strict=True)]


def lengths(batch):
    require(type(batch) is list and len(batch) == p.MICRO, 'microbatch length')
    for i,t in batch:
        require(type(i) is int and type(t) is int and 0 <= i < 80 and 0 <= t < 235, 'invalid training draw')
    return [min(235-t, WINDOW) for _,t in batch]


def expected(stream):
    result = []
    for j in range(0,len(stream),p.MICRO):
        result.extend(lengths(stream[j:j+p.MICRO]))
    return dict(mask=digest(result), positions=digest(stream), time_slots=sum(result),
                nonzero_grad_elements=32*sum(result), backward_calls=len(result)//p.MICRO)


def verify_gate(doc,h):
    rows = pilot(h)
    fixed = dict(identity=identity(h), draws=rows, inputs=p.ARM_PINS[h], updates=0,
                 views=p.expected_views(h,rows), gradients=expected(rows))
    require(set(doc) == set(fixed)|{'loss','norm','token_pins'} and
            all(encode(doc[k]) == encode(v) for k,v in fixed.items()), 'gate roster or observed gradients')
    require(p.numbers([doc['loss'],doc['norm']],2) and doc['norm'] > 0, 'gate loss or gradient')
    tokens = doc['token_pins']
    require(set(tokens) == set(p.DEV)-{p.DEV[h]} and len(set(tokens.values())) == 2 and
            all(map(p.pins_ok,tokens.values())), 'language coverage')
    return digest(doc)


def verify_gates(gates):
    require(type(gates) is list and len(gates) == 3, 'all three pilots required')
    tokens = {}
    for h,g in enumerate(gates):
        verify_gate(g,h)
        for name, pin in g['token_pins'].items():
            require(tokens.setdefault(name, pin) == pin, 'token drift')
    require(len(set(tokens.values())) == 3, 'token collision')
    return digest(gates)


def verify_training(doc,h,g):
    stream = positions(h)
    fixed = dict(identity=identity(h), gate=verify_gate(g,h), inputs=p.ARM_PINS[h],
                 updates=p.STEPS, gradients=expected(stream), token_pins=g['token_pins'],
                 views=p.expected_views(h,stream))
    require(set(doc) == set(fixed)|{'initial_fit','final_fit','snapshot','noise','history_digest'} and
            all(encode(doc[k]) == encode(v) for k,v in fixed.items()), 'training contract drift')
    require(fixed['gradients']['time_slots'] == 46948 and len(fixed['views']) == 80 and
            all(p.pins_ok(doc[k]) for k in ('snapshot','noise','history_digest')) and
            doc['snapshot'] != fixed['identity']['base'], 'unconfirmed updates')
    require(all(p.numbers(doc[k],8) for k in ('initial_fit','final_fit')), 'missing full-block audit')
    return digest(doc)


def verify_all(docs,gates):
    verify_gates(gates)
    require(type(docs) is list and len(docs) == 3, 'missing training receipt')
    historical = read(p.HERE/'training.json')
    require(digest(historical) == PARENT, 'historical evidence changed')
    for h,record in enumerate(docs):
        verify_training(record,h,gates[h])
        for k in ('noise','token_pins','initial_fit'):
            require(encode(historical[h][k]) == encode(record[k]), 'incomparable initial conditions: '+k)
    require(len({x['snapshot'] for x in docs+historical}) == 6, 'reused snapshots')
    return digest(docs)


def fit_gate(before,after,correct):
    """The loss never licenses a generalization claim without the eight paired grasps."""
    require(p.numbers(before,8) and p.numbers(after,8), 'invalid loss controls')
    require(type(correct) is list and len(correct) == 8 and all(type(b) is bool for b in correct),
            'incomplete or nonboolean grasp controls')
    return mean(after) < mean(before) and sum(correct) >= 6
