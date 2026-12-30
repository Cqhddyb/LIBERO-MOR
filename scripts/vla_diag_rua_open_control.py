"""Matched-proposal Direct / Fixed / Hybrid / Takeover control for a trusted Atlas host.

An arm changes whose freshly computed commands may be written, not who is
queried. This is a lockstep interface comparison, never an environment judge.
Use isolated workers behind the two data-only callbacks for real submissions.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
from itertools import combinations
import json
import os
from pathlib import Path
from time import monotonic_ns
from typing import NamedTuple

import numpy as np

if __package__:
    from .vla_diag_rua_deadline import CommandWindow, WallDeadline, require
    from .vla_diag_rua_hybrid import INPUTS
else:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from vla_diag_rua_deadline import CommandWindow, WallDeadline, require
    from vla_diag_rua_hybrid import INPUTS


VERSION = 'rua-open-osc-paired-v1'
ARMS = ('direct', 'fixed', 'hybrid', 'takeover')
STEP_NS = 50_000_000
LIMIT_NS = 120_000_000_000
TICKS, CHUNK = 280, 10
SHAPE = (256, 256, 3)
COSTS = ('packet', 'upper_wait', 'skill_wait', 'dispatch')


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('ascii')


def pin(value):
    return sha256(encode(value)).hexdigest()


def valid(s):
    return type(s) is str and len(s) == 64 and all(c in '0123456789abcdef' for c in s)


def plan(index, start, instruction, upper_id, skill_id):
    """The organizer, not the participant, commits the ordinal, start and two actors."""
    require(type(index) is int and index >= 0 and type(instruction) is str and instruction.strip()
            and all(valid(x) for x in (start, upper_id, skill_id)), 'bad registration')
    return dict(schema=VERSION, index=index, start=start, instruction=pin(instruction),
                upper=upper_id, skill=skill_id)


def order(index):
    require(type(index) is int and index >= 0, 'bad ordinal')
    k = index % len(ARMS)
    return ARMS[k:] + ARMS[:k]


def trial_key(reg, arm):
    # Ordinal controls execution order, not identity. Renumbering a request must not unlock it.
    return pin([{k: v for k, v in reg.items() if k != 'index'}, arm])


class Packet(NamedTuple):
    """Only the four fields below cross the trust boundary. Arrays are read-only."""
    text: str
    front: bytes
    wrist: bytes
    state: bytes

    def digest(self):
        return pin([sha256(x).hexdigest() for x in (self.text.encode('utf8'), *self[1:])])

    def arrays(self):
        return (np.frombuffer(self.front, np.uint8).reshape(SHAPE),
                np.frombuffer(self.wrist, np.uint8).reshape(SHAPE),
                np.frombuffer(self.state, '<f4').reshape(9))


def observe(text, raw):
    """One camera pair, no geometry or simulator handles. Preserve measured world coordinates."""
    images = [np.asarray(raw[k]) for k in INPUTS[:2]]
    require(all(x.shape == SHAPE and x.dtype == np.uint8 for x in images), 'wrong RGB format')
    state = [np.asarray(raw[k]) for k in INPUTS[2:]]
    require(all(x.shape == (n,) and x.dtype.kind == 'f' for x, n in zip(state, (3, 4, 2), strict=True)),
            'wrong proprioception')
    flat = np.concatenate(state).astype('<f4')
    require(np.isfinite(flat).all() and .999 <= np.linalg.norm(flat[3:7]) <= 1.001, 'bad measured pose')
    return Packet(text, images[0].tobytes(), images[1].tobytes(), flat.tobytes())


def _commands(block):
    require(type(block) is np.ndarray and block.dtype == np.float32 and block.shape == (CHUNK, 7)
            and np.isfinite(block).all() and np.abs(block).max() <= 1, 'expected normalized float32[10,7]')
    return block.copy(order='C')


def _fingerprints(block):
    return [sha256(row.astype('<f4', copy=False).tobytes()).hexdigest() for row in block]


def _writer(arm, tick, delegate, opening):
    if arm == 'direct':
        return 'direct'
    if arm == 'fixed':
        return 'skill'
    if tick % (2 * CHUNK) == 0:
        return 'skill' if delegate else 'direct'
    if arm == 'takeover' and not delegate:
        return 'direct'
    return opening


class Interrupted(RuntimeError):
    """Never retry a spent arm. The attached record is diagnostic, not scoreable."""
    def __init__(self, record):
        super().__init__(record['stop'])
        self.record = record


def execute(store, registration, arm, instruction, initial, step, upper, skill, *, clock=monotonic_ns):
    """Run ONE arm. Give untrusted processes only Packet contents, never these callbacks.

    upper(p) -> (p.digest(), bool delegate, float32[10,7]); skill(p) -> (p.digest(), float32[10,7]).
    step(command) -> fresh observation after a single confirmed simulator tick.
    `store` is an existing persistent, evaluator-owned reservation directory.
    Returns (private applied commands, public transport receipt). Require an
    independent full physical replay before considering a task outcome.
    """
    reg = dict(registration)
    require(arm in ARMS and reg == plan(reg['index'], reg['start'], instruction, reg['upper'], reg['skill']),
            'changed enrollment')
    key = trial_key(reg, arm)
    # Reserve before the first call. A crashed run leaves a permanent spent key.
    with (Path(store) / (key + '.spent')).open('xb') as f:
        f.write(encode(dict(key=key, plan=pin(reg), arm=arm)) + b'\n')
        f.flush()
        os.fsync(f.fileno())
    rows, applied = [], []
    record = dict(key=key, arm=arm, plan=pin(reg), rows=rows, score=None)
    obs = initial
    host = ticket = None
    phase = 'start'
    start = last = None

    def stamp():
        nonlocal last, start
        now = clock()
        require(type(now) is int and now >= 0 and (last is None or now >= last), 'invalid clock')
        if start is None:
            start = now
        last = now
        return now

    def meter():
        now = stamp()
        if now - start >= LIMIT_NS:
            raise WallDeadline('wall budget exhausted')
        return now

    def advance(u):
        nonlocal obs
        require(u.dtype == np.float32 and u.shape == (7,) and
                u.tobytes() == chosen[len(applied) - tick].tobytes(), 'changed in transport')
        sent = u.copy()
        obs = step(u)
        require(u.tobytes() == sent.tobytes(), 'backend modified the input buffer')
        applied.append(sent)
        return obs

    try:
        host = CommandWindow(instruction, initial, advance, budget=TICKS, wall_ns=LIMIT_NS, clock=stamp)
        opening = None
        for tick in range(0, TICKS, CHUNK):
            phase = 'observation'
            require(host.tick == len(applied) == tick, 'stale state')
            a = meter()
            packet = observe(instruction, obs)
            question = packet.digest()
            b = meter()
            phase = 'upper'
            seen, delegate, direct = upper(packet)
            c = meter()
            require(valid(seen) and seen == question and type(delegate) is bool, 'unmatched upper response')
            direct = _commands(direct)  # freeze before any other callback
            phase = 'skill'
            e = meter()
            seen, other = skill(packet)
            f = meter()
            require(valid(seen) and seen == question, 'unmatched skill response')
            other = _commands(other)
            writer = _writer(arm, tick, delegate, opening)
            if tick % (2 * CHUNK) == 0:
                opening = writer
            chosen = other if writer == 'skill' else direct
            phase = 'dispatch'
            g = meter()
            ticket = host.issue(writer, CHUNK, frame=tick)
            reply = host.submit(ticket, chosen.tolist())
            h = stamp()
            require(reply == host.status(ticket), 'inconsistent acknowledgement')
            if reply['wall_reached'] or reply['status'] == 'expired':
                raise WallDeadline('deadline during execution')
            require(reply == dict(writer=writer, start=tick, requested=CHUNK, status='completed',
                                  acknowledged=CHUNK, executed=CHUNK, wall_reached=False), 'partial dispatch')
            rows.append(dict(tick=tick, packet=question, delegate=delegate, writer=writer,
                             upper=_fingerprints(direct), skill=_fingerprints(other),
                             applied=_fingerprints(applied[tick:]),
                             ns=dict(packet=b-a, upper_wait=c-b, skill_wait=f-e, dispatch=h-g)))
            ticket = None
        phase = 'close'
        grants = host.grants
        status = host.availability()
        if status['wall_ns_left'] == 0:
            raise WallDeadline('late close')
        require(host.tick == len(applied) == TICKS and not status['can_submit'] and not status['can_issue'],
                'unclosed window')
        wall = LIMIT_NS - status['wall_ns_left']
        record.update(grants=grants, ticks=TICKS, sim_ns=TICKS * STEP_NS, wall_ns=wall,
                      other_ns=wall-sum(sum(row['ns'].values()) for row in rows))
        audit_arm(reg, record)
        return np.stack(applied), record
    except Exception as exc:
        try:
            elapsed = stamp() - start if start is not None else None
        except Exception:  # A broken clock cannot determine elapsed time.
            elapsed = None
        status = host.status(ticket) if ticket is not None else None
        unknown = status is not None and status['executed'] is None
        known = host.tick if host is not None else 0
        stop = ('unknown_execution' if unknown else 'deadline' if isinstance(exc, WallDeadline)
                else 'worker_timeout' if isinstance(exc, TimeoutError) and phase in ('upper', 'skill')
                else 'rejected')
        record.update(stop=stop, phase=phase, acknowledged=known, executed=None if unknown else known,
                      acknowledged_sim_ns=known * STEP_NS, ticket_status=status,
                      grants=host.grants if host is not None else [],
                      observed_wall_ns=elapsed)
        raise Interrupted(record) from exc


def _check_registration(reg):
    require(type(reg) is dict and set(reg) == {'schema', 'index', 'start', 'instruction', 'upper', 'skill'}
            and reg['schema'] == VERSION and type(reg['index']) is int and reg['index'] >= 0
            and all(valid(reg[k]) for k in ('start', 'instruction', 'upper', 'skill')), 'bad registration')


def audit_arm(reg, record):
    """Rebuild writer selection from proposals, not declared roles or reported scores."""
    _check_registration(reg)
    require(type(record) is dict and set(record) == {'key', 'arm', 'plan', 'rows', 'score', 'grants', 'ticks',
                                                   'sim_ns', 'wall_ns', 'other_ns'}, 'missing or truncated arm')
    arm, rows = record['arm'], record['rows']
    require(arm in ARMS and record['plan'] == pin(reg) and record['key'] == trial_key(reg, arm)
            and record['score'] is None and type(rows) is list and len(rows) == TICKS // CHUNK, 'wrong arm')
    require(type(record['ticks']) is int and record['ticks'] == TICKS
            and type(record['sim_ns']) is int and record['sim_ns'] == TICKS * STEP_NS, 'wrong clock')
    costs = dict.fromkeys(COSTS, 0)
    grants = []
    requests = switches = effective = changes = 0
    for i, row in enumerate(rows):
        tick = i * CHUNK
        require(type(row) is dict and set(row) == {'tick', 'packet', 'delegate', 'writer', 'upper', 'skill',
                                                    'applied', 'ns'}, 'unexpected evidence')
        require(type(row['tick']) is int and row['tick'] == tick and valid(row['packet'])
                and type(row['delegate']) is bool, 'stale or missing input')
        for field in ('upper', 'skill', 'applied'):
            values = row[field]
            require(type(values) is list and len(values) == CHUNK and all(valid(x) for x in values),
                    'malformed action commitments')
        # The opening decision holds over both proposals. Only D can narrow an open skill window.
        first = rows[i - i % 2]['delegate']
        ask = bool(i % 2 and first and not row['delegate'])
        requests += ask
        take = ask and arm == 'takeover'
        switches += take
        effective += take and row['upper'] != row['skill']
        use_skill = arm == 'fixed' or (arm in ('hybrid', 'takeover') and first and not take)
        require(row['writer'] == ('skill' if use_skill else 'direct')
                and row['applied'] == row['skill' if use_skill else 'upper'], 'unauthorized command stream')
        changes += i > 0 and rows[i-1]['writer'] != row['writer']
        if use_skill:
            end = tick + CHUNK
            grants.append(dict(start=tick, end=end, limit=end, reason='completed', remaining=TICKS-end,
                               returned=True, physical_can_act=end < TICKS))
        charges = row['ns']
        require(type(charges) is dict and set(charges) == set(costs)
                and all(type(n) is int and n >= 0 for n in charges.values()), 'invalid timing')
        for key in costs:
            costs[key] += charges[key]
    require(encode(record['grants']) == encode(grants), 'missing, extra, or late delegation return')
    wall, other = record['wall_ns'], record['other_ns']
    require(type(other) is int and other >= 0 and type(wall) is int and 0 < wall < LIMIT_NS
            and wall == other + sum(costs.values()), 'unreconciled wall clock')
    return dict(upper_calls=len(rows), skill_calls=len(rows), delegated_ticks=CHUNK*len(grants),
                direct_ticks=TICKS-CHUNK*len(grants), returned=len(grants),
                actionable_returns=sum(x['physical_can_act'] for x in grants), writer_changes=changes,
                proposed_skill_to_direct=requests, accepted_takeovers=switches,
                takeovers_with_distinct_commands=effective, sim_ns=TICKS*STEP_NS, wall_ns=wall,
                wall_minus_sim_ns=wall-TICKS*STEP_NS, inside_wall_ns=dict(costs, other=other),
                wait_inside_wall_ns=costs['upper_wait']+costs['skill_wait'])


def _contrast(left, right):
    first_writer = first_command = None
    same_prefix_queries = different_writers = different_commands = 0
    for a, b in zip(left, right, strict=True):
        # After a command differs, later inputs are outcomes of different histories.
        if first_command is None:
            require(all(a[k] == b[k] for k in ('packet', 'upper', 'delegate', 'skill')),
                    'observations or proposals differ under an identical action prefix')
            same_prefix_queries += 1
        if a['writer'] != b['writer']:
            if first_writer is None:
                first_writer = a['tick']
            different_writers += CHUNK
        for j, (x, y) in enumerate(zip(a['applied'], b['applied'], strict=True)):
            if x != y:
                if first_command is None:
                    first_command = a['tick'] + j
                different_commands += 1
    return dict(shared_command_prefix=TICKS if first_command is None else first_command,
                first_writer_difference=first_writer, first_command_difference=first_command,
                matched_prefix_queries=same_prefix_queries, ticks_different_writer=different_writers,
                ticks_different_command=different_commands)


def verify(doc, expected_plan, seal):
    """Use independently retained hashes; this checks consistency, not origin or a physical outcome."""
    require(type(doc) is dict and set(doc) == {'registration', 'arms'} and pin(doc) == seal,
            'wrong receipt seal')
    reg = doc['registration']
    _check_registration(reg)
    require(pin(reg) == expected_plan and type(doc['arms']) is list and len(doc['arms']) == len(ARMS),
            'wrong registration or incomplete quartet')
    stats, traces = {}, {}
    for role, receipt in zip(order(reg['index']), doc['arms'], strict=True):
        stats[role] = audit_arm(reg, receipt)
        require(receipt['arm'] == role, 'duplicate or reordered arm')
        traces[role] = receipt['rows']
    pairs = {x+'__'+y: _contrast(traces[x], traces[y]) for x, y in combinations(ARMS, 2)}
    return dict(schema=VERSION, plan=expected_plan, arms=stats, comparisons=pairs,
                physical_replay_verified=False, score=None)


def read(path):
    def unique(items):
        value = dict(items)
        require(len(value) == len(items), 'duplicate JSON key')
        return value
    return json.loads(Path(path).read_bytes(), object_pairs_hook=unique)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('receipts', type=Path, help='one complete four-arm document')
    cli.add_argument('--plan', required=True, help='trusted registration digest')
    cli.add_argument('--seal', required=True, help='trusted collection digest')
    args = cli.parse_args()
    print(encode(verify(read(args.receipts), args.plan, args.seal)).decode('ascii'))


if __name__ == '__main__':
    main()
