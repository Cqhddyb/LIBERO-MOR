"""Trusted Open Control acquisition: one fresh pair per decision for equal-access actors.

This is a host adapter, not an independent physical judge, a sandbox, or proof of
sensor honesty. Do not give the source, time stamps or receipts to the actors.
"""
import argparse
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import sys
from time import monotonic_ns
from typing import NamedTuple

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import packet_channels333 as pc
from packet_channels333 import oc, pin, require, valid

VERSION = 'open-control-shared-sample-v1'
VIEWS = ('front', 'wrist')


class Stamp(NamedTuple):
    episode: str  # private host identity, distinct for every reset
    tick: int     # physical tick since handover, independent of actor calls
    state: str    # evaluator's physical state commitment, NOT the actor state


class Image(NamedTuple):
    camera: str
    stamp: Stamp  # acquisition stamp, not the time of a subsequent cache lookup
    pixels: np.ndarray


def _check(stamp, episode, tick):
    require(type(stamp) is Stamp and stamp.episode == episode and type(stamp.tick) is int
            and stamp.tick == tick and valid(stamp.state), 'wrong episode, tick or state')


class _View:
    """The original bridge may ask for proprioception before it asks for RGB."""
    def __init__(self, session, tick):
        self.session = session
        self.tick = tick
        self.raw = None
        self.pair = None

    def __getitem__(self, key):
        session = self.session
        require(session.current is self and key in oc.INPUTS, 'stale view or private field')
        if self.raw is None:
            self.raw = session.measure(self.tick)
        if key in oc.INPUTS[:2]:
            if self.pair is None:
                self.pair = session.acquire(self.tick)
            return self.pair[key]
        return self.raw[key]


class _Session:
    def __init__(self, episode, source, clock):
        require(valid(episode), 'expected a fresh episode digest')
        self.episode, self.source, self.clock = episode, source, clock
        self.states, self.calls = [], []
        self.current = _View(self, 0)

    def at(self, tick):
        stamp = self.source.position()
        _check(stamp, self.episode, tick)
        return stamp

    def measure(self, tick):
        require(tick == len(self.states), 'missing or repeated measurement')
        stamp = self.at(tick)
        raw = self.source.proprio()
        require(set(raw) == set(oc.INPUTS[2:]), 'only measured channels allowed')
        frozen = {k: np.array(raw[k], copy=True) for k in oc.INPUTS[2:]}
        require(self.at(tick) == stamp, 'motion during proprioception')
        self.states.append(stamp.state)
        return frozen

    def acquire(self, tick):
        require(tick == len(self.calls)*oc.CHUNK < oc.TICKS and len(self.states) == tick+1,
                'not the next acquisition')
        before = self.at(tick)
        require(before.state == self.states[tick], 'pose and image not aligned')
        started = self.clock()
        images = self.source.capture()
        require(type(images) is tuple and len(images) == 2, 'one front/wrist pair required')
        frozen, tags = {}, []
        for key, camera, image in zip(oc.INPUTS[:2], VIEWS, images, strict=True):
            require(type(image) is Image and image.camera == camera, 'wrong camera order')
            _check(image.stamp, self.episode, tick)
            require(image.stamp == before, 'camera and physical source differ')
            rgb = image.pixels
            require(type(rgb) is np.ndarray and rgb.dtype == np.uint8 and rgb.shape == oc.SHAPE, 'bad RGB')
            frozen[key] = rgb.copy()
            tags.append(dict(camera=camera, stamp=image.stamp._asdict(),
                             rgb=sha256(frozen[key].tobytes()).hexdigest()))
        finished = self.clock()
        require(type(started) is int and type(finished) is int and 0 <= started < finished, 'invalid sensor timer')
        require(self.at(tick) == before, 'motion during acquisition')
        self.calls.append(dict(tick=tick, images=tags, camera_ns=finished-started))
        return frozen

    def advance(self, action):
        tick = self.current.tick
        require(len(self.calls) == 1+tick//oc.CHUNK and len(self.states) == tick+1 and
                self.at(tick).state == self.states[tick], 'state drift before dispatch')
        self.source.step(action)
        self.current = _View(self, tick+1)
        return self.current


def execute(store, reg, arm, text, episode, source, upper, skill, *, clock=monotonic_ns):
    """Single attempt. Source methods: position(), proprio(), capture(), step(action).

    All physical reads happen inside oc.execute, after its permanent reservation.
    Never retry on any exception, including a post-run verification failure.
    """
    session = _Session(episode, source, clock)
    a, b = [], []
    tape, wire = oc.execute(store, reg, arm, text, session.current, session.advance,
                            pc.instrument(upper, a), pc.instrument(skill, b), clock=clock)
    require(oc._fingerprints(tape) == [h for row in wire['rows'] for h in row['applied']], 'wrong action tape')
    record = dict(schema=VERSION, episode=episode, states=session.states, reads=session.calls,
                  delivered=pc.bind(reg, wire, a, b))
    check_arm(reg, wire, record, episode)
    return tape, wire, record


def execute_pipes(store, reg, arm, text, episode, source, upper_argv, skill_argv):
    """Same binary and shutdown contract as open_pipes333; not an OS sandbox."""
    from contextlib import ExitStack
    from time import get_clock_info, perf_counter_ns
    import open_pipes333 as pipes
    clock = get_clock_info('perf_counter')
    require(clock.monotonic and not clock.adjustable and clock.resolution <= 1e-6, 'coarse wall clock')
    delivered = None
    try:
        with ExitStack() as stack:
            upper = stack.enter_context(pipes.peer(upper_argv, 'upper'))
            skill = stack.enter_context(pipes.peer(skill_argv, 'skill'))
            end = perf_counter_ns()+oc.LIMIT_NS
            delivered = execute(store, reg, arm, text, episode, source,
                                lambda p: upper(p, end), lambda p: skill(p, end), clock=perf_counter_ns)
    except Exception as exc:
        if delivered is not None:
            raise pipes.BadExit(delivered[1]) from exc
        raise
    return delivered


def check_arm(reg, wire, record, episode):
    """Consistency only. For publication use verify() with the independently retained seals."""
    metrics = oc.audit_arm(reg, wire)
    require(type(record) is dict and set(record) == {'schema','episode','states','reads','delivered'}
            and record['schema'] == VERSION and valid(episode) and record['episode'] == episode,
            'unbound episode')
    trace, reads, delivered = record['states'], record['reads'], record['delivered']
    require(type(trace) is list and len(trace) == oc.TICKS+1 and all(map(valid, trace)) and
            type(reads) is list and len(reads) == len(wire['rows']) and type(delivered) is dict, 'missing evidence')
    parts = pc.validate(reg, wire, delivered, pin(delivered))
    total = 0
    for group, q, channels in zip(reads, wire['rows'], parts, strict=True):
        tick = q['tick']
        expected = [dict(camera=view, stamp=Stamp(episode, tick, trace[tick])._asdict(),
                         rgb=channels[view]) for view in VIEWS]
        require(type(group) is dict and set(group) == {'tick','camera_ns','images'} and
                type(group['tick']) is int and group['tick'] == tick and
                oc.encode(group['images']) == oc.encode(expected), 'missing, extra or mismatched camera')
        ns = group['camera_ns']
        require(type(ns) is int and 0 < ns <= q['ns']['packet'], 'camera charge outside packet time')
        total += ns
    return dict(camera_pairs=len(reads), packets_to_each=len(reads), camera_inside_packet_ns=total,
                packet_inside_wall_ns=metrics['inside_wall_ns']['packet'],
                actor_wait_inside_wall_ns=metrics['wait_inside_wall_ns'],
                wall_ns=metrics['wall_ns'], sim_ns=metrics['sim_ns'], returned=metrics['returned'],
                actionable_returns=metrics['actionable_returns'])


def verify(doc, expected_plan, seal):
    """All four arms or no report. Never waive original observation/proposal equality."""
    require(valid(seal) and pin(doc) == seal and type(doc) is dict and set(doc) == {'control','records'},
            'bad acquisition commitment')
    control, records = doc['control'], doc['records']
    original = oc.verify(control, expected_plan, pin(control))
    require(type(records) is list and len(records) == len(oc.ARMS) and
            all(type(r) is dict and valid(r.get('episode')) for r in records) and
            len({r['episode'] for r in records}) == len(oc.ARMS), 'missing or shared reset')
    arms, traces = {}, {}
    for wire, r in zip(control['arms'], records, strict=True):
        arm = wire['arm']
        arms[arm] = check_arm(control['registration'], wire, r, r['episode'])
        traces[arm] = r['states']
    for a, b in combinations(oc.ARMS, 2):
        # After n identical applied actions, the states at time n must still match.
        n = original['comparisons'][a+'__'+b]['shared_command_prefix']
        require(traces[a][:n+1] == traces[b][:n+1], 'physical histories differ before command divergence')
    return dict(schema=VERSION, plan=expected_plan, seal=seal, arms=arms,
                comparisons=original['comparisons'], physical_replay_verified=False, score=None)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('receipts', type=Path)
    cli.add_argument('--plan', required=True)
    cli.add_argument('--seal', required=True)
    args = cli.parse_args()
    print(oc.encode(verify(oc.read(args.receipts), args.plan, args.seal)).decode('ascii'))
