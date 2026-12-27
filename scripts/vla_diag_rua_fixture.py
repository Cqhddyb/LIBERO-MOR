"""Opt-in 560-tick continuous control for Atlas fixture trials, NOT the 280-tick core.

Only the trusted evaluator constructs this host. Workers never get the clock,
tickets, post-step callback, ground truth, controllers or native observations.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

if __package__:
    from .vla_diag_rua_deadline import CommandWindow, require
    from .vla_diag_rua_declaration import DeclarationWindow
    from .vla_diag_rua_hybrid import Frames, Hybrid, INPUTS, MAX_BLOCK
else:
    from vla_diag_rua_deadline import CommandWindow, require
    from vla_diag_rua_declaration import DeclarationWindow
    from vla_diag_rua_hybrid import Frames, Hybrid, INPUTS, MAX_BLOCK

PROFILE = 'atlas-fixture-osc-7-f32-560-v1'
HORIZON = 560
HALF = 280
PATHS = ('DD', 'DS', 'SD', 'SS')


class _ActionMeter:
    """Only the validated continuous action blocks of Hybrid.submit, never legacy pose/stop calls."""
    def __init__(self, instruction, initial, step, budget):
        require(type(budget) is int and budget == HORIZON, 'fixture profile requires exactly 560 ticks')
        require(type(instruction) is str and instruction and callable(step), 'invalid trusted session')
        self.steps = 0
        self.budget = budget
        self._step = step

    def request(self, request):
        require(set(request) == {'op', 'actions'} and request['op'] == 'actions', 'continuous actions only')
        block = np.array(request['actions'], dtype=np.float32, copy=True)
        require(block.ndim == 2 and block.shape[1] == 7 and 1 <= len(block) <= MAX_BLOCK and
                len(block) <= self.budget-self.steps and np.isfinite(block).all() and np.abs(block).max() <= 1,
                'invalid continuous action block')
        for action in block:
            # Hybrid._advance validates the acknowledgement before counting the tick.
            self._step(action.copy())
            self.steps += 1


class FixtureHybrid(Hybrid):
    """Same leases and RGB permissions as Hybrid; explicitly restricted to the long fixture task."""
    _meter = _ActionMeter

    def __init__(self, instruction, initial, step, *, budget=HORIZON, frames=None):
        require(callable(step), 'missing step callback')
        super().__init__(instruction, initial, step, budget=budget, frames=frames)


class FixtureCommandWindow(CommandWindow):
    """Use one wall deadline and one physical clock across both halves."""
    _host_type = FixtureHybrid


class FixtureDeclarationWindow(DeclarationWindow):
    """The final image and one declaration use the same original deadline."""
    _host_type = FixtureHybrid


def action_hash(tape):
    return hashlib.sha256(tape.astype('<f4', copy=False).tobytes()).hexdigest()


def validate(tape):
    require(type(tape) is np.ndarray and tape.shape == (HORIZON, 7) and tape.dtype == np.float32 and
            np.isfinite(tape).all() and np.abs(tape).max() <= 1, 'need a finite normalized 560x7 float32 tape')


def synthetic():
    data = np.linspace(-1., 1., HORIZON*7, dtype=np.float32).reshape(HORIZON, 7)
    data[HALF-1, -1], data[HALF, -1] = -0., 0.
    return data


def audit(tape, path):
    """Transport test only: synthetic sensors and logical clock, no simulator or policy score."""
    validate(tape)
    require(path in PATHS and MAX_BLOCK == 20, 'unregistered writer path or block size')
    observed, captures, receipts = [], [], []
    obs = dict(zip(INPUTS[2:], (np.zeros(3), np.array([0., 0., 0., 1.]), np.zeros(2)), strict=True))

    def step(u):
        require(u.dtype == np.float32 and u.shape == (7,), 'untyped action')
        observed.append(u.copy())
        return obs

    def capture(camera):
        captures.append((len(observed), camera))
        return np.full((256, 256, 3), len(observed)//HALF, dtype=np.uint8)

    frames = Frames(capture, lambda t, c, p, x: x, version=PROFILE, permissions={'audit':('front',)})
    host = FixtureDeclarationWindow('transport check', obs, step, budget=HORIZON, wall_ns=HORIZON+1,
                                    frames=frames, cameras=('front',), profile='audit', clock=lambda:len(observed))
    first_ticket = None
    for t in range(0, HORIZON, MAX_BLOCK):
        if t in (0, HALF):
            require(host.availability() == dict(wall_ns_left=HORIZON+1-t, physical_ticks_left=HORIZON-t,
                                                can_issue=True, can_submit=False), 'clock restarted')
            if t == HALF:
                require(host.status(first_ticket) == receipts[0], 'lost the first ticket')
            x = host.read('front', frame=t, profile='audit')
            x.fill(255)
            require(np.all(host.read('front', frame=t, profile='audit') == t//HALF), 'mutated or stale cache')
        writer = 'direct' if path[t//HALF] == 'D' else 'skill'
        ticket = host.issue(writer, MAX_BLOCK, frame=t)
        if not t:
            first_ticket = ticket
        values = tape[t:t+MAX_BLOCK].tolist()
        receipt = host.submit(ticket, values)
        require(receipt == host.status(ticket) == dict(writer=writer, start=t, requested=MAX_BLOCK,
                status='completed', acknowledged=MAX_BLOCK, executed=MAX_BLOCK, wall_reached=False), 'wrong receipt')
        receipts.append(receipt)
        try:
            host.submit(ticket, values)
        except ValueError:
            pass
        else:
            raise ValueError('spent ticket accepted')
        require(host.tick == len(observed) == t+MAX_BLOCK and host.status(ticket) == receipt, 'replayed command')
    require(host.tick == HORIZON and not host.availability()['can_issue'], 'physical horizon not enforced')
    token, view = host.begin_declaration(frame=HORIZON)
    require(np.all(view['front'] == 2) and captures == [(t, 'front') for t in (0, HALF, HORIZON)] and
            frames.requests == 5 and frames.hits == 2, 'terminal sensor mismatch')
    # No agent answered this transport test. Never fabricate a success or failure declaration.
    status = host.finish_declaration(token, None)
    require(status['status'] == 'not_received' and status['choice'] is None and
            status['elapsed_ns'] == HORIZON and status == host.declaration_status(token), 'terminal status drift')
    grants = host.grants
    expected = [dict(start=t, limit=t+MAX_BLOCK, end=t+MAX_BLOCK, reason='completed',
                     remaining=HORIZON-t-MAX_BLOCK, returned=True, physical_can_act=t+MAX_BLOCK < HORIZON)
                for t in range(0, HORIZON, MAX_BLOCK) if path[t//HALF] == 'S']
    require(grants == expected, 'incorrect hand-back')
    actual = np.stack(observed)
    require(actual.tobytes() == tape.tobytes(), 'continuous action bytes changed')
    return dict(profile=PROFILE, path=path, first=action_hash(actual[:HALF]), commands=action_hash(actual),
                ticks=len(actual), blocks=len(receipts), returned=len(grants),
                actionable=sum(g['physical_can_act'] for g in grants), terminal_grants=int(path[1] == 'S'),
                spent_rejections=len(receipts), captures=frames.captures, hits=frames.hits,
                declaration=status['status'])


def self_check():
    tape = synthetic()
    rows = [audit(tape, p) for p in PATHS]
    require([x['returned'] for x in rows] == [0, 14, 14, 28] and
            [x['actionable'] for x in rows] == [0, 13, 14, 27] and
            len({(x['first'], x['commands']) for x in rows}) == 1, 'different writer results')
    return rows


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    source = ap.add_mutually_exclusive_group(required=True)
    source.add_argument('--self-check', action='store_true')
    source.add_argument('--tape', type=Path)
    args = ap.parse_args()
    if args.self_check:
        rows = self_check()
    else:
        data = np.load(args.tape, allow_pickle=False)
        rows = [audit(data, p) for p in PATHS]
    print(json.dumps(rows, sort_keys=True, indent=2))
