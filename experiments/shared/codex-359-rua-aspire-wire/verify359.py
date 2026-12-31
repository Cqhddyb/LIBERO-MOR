"""Recount the public wire projection against 052/106 and replay the 044 accounting only."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import re
from pathlib import Path

from session359 import (CASES, HERE, RGB, Session, commands, digest, live, need, packet,
                        pixels, schedule)

# Immutable public input binding, excluding only the checkout-path-dependent raw receipt.
SOURCE = '572959f9506b8e74ed4154d994f2d5eba055f7284c9ec898736c565ddd4b812a'
# Commitments to the cumulative program hashes observed on the pinned worker (not prompts).
PROGRAMS = {
    'practice': '1e1a6b7a17b394eec971780015e0cd17fd76ff2dbc70e721b680765f34205c3f',
    'archive': '1617f720d2306d0ba74fc698dea343de31614290d6bfa1c38637cf0d6952dec5',
    'no_revise': '592fc4158f06b759d4c6294570c55d273bd1c36e551a5cded7100ccc2ea5e89f',
    'main_only': '0fc55ef48f718b2c1be2a5ff63e886eedcfb8c9c70d43886f309da0811d3e885',
    'overspend': 'a6b8ead932645c9b853997ab6e0313a0116a01dcbef8b6e1386c7e11184c0110',
}
INPUT = ['exam/prompts', 'exam/instruction', 'exam/seed', 'exam/generation', 'exam/step_budget', 'exam/tools']
CORE = ['exam/frame', 'exam/simulation_time_s', 'exam/step_budget', 'robot/left/qpos', 'robot/left/qvel']
STATE = CORE + ['view/description', 'robot/right/qpos', 'robot/right/qvel']
BUDGET = ['exam/step_budget']


def exact(a, b, message):
    need(live.encode(a) == live.encode(b), message)


def replay(case, rows, manifest, skills, observed):
    """Generate expected events from the fixture, not from reported decisions/steps."""
    session = Session(case, rows, manifest)
    play = case == 'practice'
    host = session.host
    programs = [e['program'] for e in observed['events'] if e.get('kind') == 'program']
    need(digest(programs) == PROGRAMS[case], 'program chain')
    worker, coordinator = 'aspire-worker', 'aspire-coordinator'
    replies = schedule(case, rows)
    terminal = replies[-1]['action']
    error = {'main_only': 'invalid_request', 'overspend': 'truncated'}.get(case)

    def emit(tool, **fields):
        event = dict(tool=tool, frame=host.frame, generation=session.generation,
                     left=host.remaining_steps, **fields)
        session.events.append(event)
        return event

    def read(keys):
        args = {'keys': keys}
        if session.pending_ref:
            args['ref'] = session.pending_ref
        session.read(args, emit('read'))

    def setup():
        read(CORE + ['view/description', 'exam/seed', 'exam/tools'])
        read(CORE)
        read(CORE)

    def record(kind, **fields):
        emit('policy.record', kind=kind, **fields)
        host.record_policy_evidence(kind)

    read(INPUT)
    if play:
        emit('model.open', role=coordinator)
    emit('model.open', role=worker)
    setup()
    for turn, reply in enumerate(replies):
        read(CORE + [RGB, 'view/description'])
        emit('model.coding', role=worker, reply=reply['action'], inherited=not play,
             rejected=(case == 'no_revise' and turn == 2),
             pixels=digest(pixels(session.seed, session.generation, host.frame).tobytes()))
        session.turn += 1
        if reply['action'] != 'append':
            continue
        if play and turn:
            emit('reset')
            host.reset()
            session.current = [0.0]*14
            session.generation += 1
            read(INPUT)
            setup()
        ids = range(turn*37, turn*37+37) if case == 'archive' else range(turn+1 if not error else 0)
        identity = dict(program=programs[turn], attempt=turn+1)
        record('program', **identity)
        if case == 'overspend':
            read(BUDGET)
        for index in ids:
            row = rows[index]
            read(BUDGET)
            groups = packet(row)
            emit('action', steps=1, end=host.frame+1, qpos=digest(row), groups=digest(groups),
                 grippers=digest([row[6], row[13]]))
            session.pending_ref = host.action(groups)['observation_ref']
            read(STATE)
        record('verification', **identity, steps=len(ids), end=host.frame,
               result={'error': error, 'ok': not error, 'steps': int(not error)})
    if play:
        read(BUDGET)
    else:
        record('verification', decision=terminal, library=skills['library'])
    emit(terminal, source='agent')
    getattr(host, terminal)(reason=replies[-1]['reason'], include_settled_attempt=play)
    if play:
        read(INPUT)
        emit('model.coding', role=coordinator)
        record('verification', decision=terminal, notes_added=1)
        emit('finish')
        host.finish(status=terminal, declaration_source='agent')
    session.closed = True
    expected = dict(session.receipt(), skills=skills)
    for i, (actual, wanted) in enumerate(zip(observed['events'], expected['events'], strict=True)):
        exact(actual, wanted, f'{case} RPC {i}: {wanted["tool"]}')
    exact(observed, expected, f'{case}: envelope, host receipts or totals')


def verify(doc, rows=None):
    need(doc['sha256'] == digest({k: v for k, v in doc.items() if k != 'sha256'}), 'receipt digest')
    need(re.fullmatch(r'3\.12\.\d+', doc['python']) and doc['runner'] in
         ('connected-windows', 'run_policy-unix'), 'runtime')
    source = doc['source']
    need(re.fullmatch('[0-9a-f]{64}', source['raw049']) and
         digest({k: v for k, v in source.items() if k != 'raw049'}) == SOURCE, 'source tree')
    exact({k: v for k, v in doc.items() if k not in ('sha256', 'source', 'sessions', 'python', 'runner')},
          dict(protocol='codex-359-aspire-wire-v1', score_boundary=live.SCORE_BOUNDARY,
               physical_actions=0, real_inference=0, vision_service_calls=0, sealed_holdout_touched=False),
          'scope')
    rows = commands() if rows is None else rows
    skills = doc['sessions'][0]['skills']
    need(set(skills) == {'files', 'manifest', 'library'} and type(skills['files']) is int and
         skills['files'] == 5 and all(re.fullmatch('[0-9a-f]{64}', skills[k]) for k in ('library', 'manifest')),
         'skill binding')
    for case, session in zip(CASES, doc['sessions'], strict=True):
        replay(case, rows, source['manifest049'], skills, session)
    events = [e for s in doc['sessions'] for e in s['events']]
    archive = doc['sessions'][1]
    rgb = sum(RGB in e.get('keys', []) for e in events)
    captures = sum(s['captures'] for s in doc['sessions'])
    return dict(archive_commands=archive['counts']['action'], archive_channels=14*len(rows),
                archive_gripper_values=2*len(rows), archive_feedback=sum(e.get('feedback', False)
                    for e in archive['events']), counts=dict(Counter(e['tool'] for e in events)),
                rpc=len(events), rgb_reads=rgb, captures=captures, cache_hits=rgb-captures,
                physical_score=None, model_score=None)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('receipt', nargs='?', type=Path, default=HERE/'receipt.json')
    args = ap.parse_args()
    data = args.receipt.read_bytes().replace(b'\r\n', b'\n')
    document = json.loads(data)
    need(data == live.encode(document)+b'\n', 'noncanonical receipt')
    print(json.dumps(verify(document), sort_keys=True))
