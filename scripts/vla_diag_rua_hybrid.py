"""Trusted Atlas host: serialize direct and delegated continuous OSC actions.

One session per instance/episode. Never pass a session, lease, renderer or
simulator into a policy process. The host selects a view profile and attaches
its own lease to the authenticated caller's commands. Only data crosses IPC.
"""
from __future__ import annotations

from contextlib import contextmanager
from threading import Lock
from time import perf_counter_ns

import numpy as np

if __package__:
    from .vla_diag_atlas_rua import Bridge, INPUTS, MAX_BLOCK, _shift
else:
    from vla_diag_atlas_rua import Bridge, INPUTS, MAX_BLOCK, _shift

PROFILE = 'atlas-osc-7-f32-v1'
OUTCOMES = ('completed', 'failed', 'interrupted', 'timeout', 'cancelled')


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


class Hybrid:
    """Synchronous, single-writer control. Timeouts are handled at block boundaries.

    An uncertain backend result closes the episode even if some ticks were
    acknowledged. Never retry such an action or infer success from a return.
    """
    _meter = Bridge

    def __init__(self, instruction, initial, step, *, budget=280, frames=None):
        self._mutex = Lock()
        self._active = None
        self._broken = False
        self._step = step
        self._frames = frames
        self._events = []
        self._bridge = self._meter(instruction, _shift(initial, False), self._advance, budget)
        if frames is not None:
            frames.bind()

    @property
    def tick(self):
        return self._bridge.steps

    @property
    def remaining(self):
        return self._bridge.budget - self.tick

    @property
    def owner(self):
        if self._broken:
            return 'unknown'
        if not self.remaining:
            return 'closed'
        return 'skill' if self._active is not None else 'direct'

    @property
    def events(self):
        return [r.copy() for r in self._events]

    @contextmanager
    def _exclusive(self):
        _require(self._mutex.acquire(blocking=False), 'concurrent or recursive request')
        try:
            _require(not self._broken, 'uncertain backend; episode closed')
            yield
        finally:
            self._mutex.release()

    def _advance(self, command):
        # Discard privileged observations and all raw camera arrays at ingress.
        return _shift(self._step(command), False)

    def _return(self, reason):
        event = self._events[-1]
        event.update(end=self.tick, reason=reason, remaining=self.remaining,
                     returned=not self._broken, can_act=not self._broken and self.remaining > 0)
        self._active = None

    @contextmanager
    def delegate(self, ticks, *, frame):
        """Bounded grant. Reaching the cap revokes it, even inside this context."""
        token = object()
        with self._exclusive():
            _require(self._active is None and type(frame) is int and self.tick == frame, 'busy or stale grant')
            _require(type(ticks) is int and 0 < ticks <= self.remaining, 'grant exceeds budget')
            self._events.append(dict(start=frame, limit=frame+ticks))
            self._active = token
        reason = 'failed'
        try:
            yield token
        except TimeoutError:
            reason = 'timeout'
            raise
        except BaseException:
            reason = 'exception'
            raise
        finally:
            # A concurrent callback cannot release the writer midway through a step.
            with self._mutex:
                if self._active is token:
                    self._return(reason)

    def release(self, lease, reason):
        with self._exclusive():
            _require(lease is not None and self._active is lease and reason in OUTCOMES, 'invalid return')
            self._return(reason)

    def submit(self, actions, *, frame, lease=None):
        """Atomic admission of 1–20 normalized seven-channel float32 commands.

        No clipping, pose conversion, sign coercion or padding. A short final
        block has to be requested explicitly. The receipt contains no sensors.
        """
        with self._exclusive():
            _require(lease is self._active and type(frame) is int and frame == self.tick, 'wrong owner or stale action')
            _require(type(actions) is list and 1 <= len(actions) <= MAX_BLOCK, 'invalid block')
            n = len(actions)
            limit = self._bridge.budget if lease is None else self._events[-1]['limit']
            if frame+n > limit:
                if lease is not None:
                    self._return('budget')
                raise ValueError('block exceeds budget')
            block = []
            for row in actions:
                _require(type(row) is list and len(row) == 7 and all(
                    type(x) in (float, int) and -1 <= x <= 1 for x in row), 'invalid OSC values')
                block.append(row.copy())
            try:
                self._bridge.request(dict(op='actions', actions=block))
                _require(self.tick == frame+n, 'unexpected step count')
            except BaseException:
                self._broken = True
                if lease is not None:
                    self._return('unknown')
                raise
            if lease is not None and self.tick == limit:
                self._return('completed')
            return dict(start=frame, end=self.tick, remaining=self.remaining,
                        writer='direct' if lease is None else 'skill')

    def read(self, camera, *, frame, profile):
        # A final observation remains available for an independent declaration.
        with self._exclusive():
            _require(self._frames is not None and type(frame) is int and frame == self.tick, 'no current frame')
            return self._frames.read(self.tick, camera, profile)


class Frames:
    """One episode, trusted fixed permissions and intervention. Cache only public RGB.

    The `capture` callback is the sensor boundary, not necessarily one GL draw.
    `publish(tick, camera, profile, rgb)` must implement the whole intervention
    deterministically, including any keyed randomness, before fan-out.
    """
    def __init__(self, capture, publish, *, version, permissions, cache=True):
        _require(type(cache) is bool and type(version) is str and version, 'invalid frame profile')
        _require(callable(capture) and callable(publish), 'sensor and intervention required')
        self._capture, self._publish = capture, publish
        self._version, self._cache = version, cache
        self._allowed = {key: frozenset(cameras) for key, cameras in permissions.items()}
        _require(self._allowed and all(type(p) is str and p and cs and all(type(c) is str and c for c in cs)
                                       for p, cs in self._allowed.items()), 'invalid grants')
        self._bound = False
        self._tick = -1
        self._values = {}
        self.requests = self.captures = self.hits = self.wait_ns = 0

    def bind(self):
        _require(not self._bound, 'frame source cannot be reused by another episode')
        self._bound = True

    @staticmethod
    def _rgb(value):
        _require(type(value) is np.ndarray and value.dtype == np.uint8 and value.shape == (256, 256, 3),
                 'expected Atlas RGB')
        return value.copy()

    def read(self, tick, camera, profile):
        _require(self._bound and type(tick) is int and tick >= max(0, self._tick), 'invalid frame')
        _require(type(camera) is str and type(profile) is str and camera in self._allowed.get(profile, ()),
                 'camera denied')
        start = perf_counter_ns()
        self.requests += 1
        try:
            if tick != self._tick:
                self._values.clear()
                self._tick = tick
            key = (self._version, profile, camera)
            if key in self._values:
                self.hits += 1
                return self._values[key].copy()
            self.captures += 1
            rgb = self._rgb(self._capture(camera))
            image = self._rgb(self._publish(tick, camera, profile, rgb))
            if self._cache:
                self._values[key] = image
            return image.copy()
        finally:
            self.wait_ns += perf_counter_ns()-start


def self_test(factory=Hybrid):
    """An adapter smoke check with distinct axis values and a short final block. No simulator."""
    obs = dict(zip(INPUTS[2:], (np.zeros(3), np.array([0.,0.,0.,1.]), np.zeros(2))))
    commands = np.linspace(-1, 1, 23*7, dtype=np.float32).reshape(23,7)
    commands[:, -1] = np.where(np.arange(23) % 2, 1., -1.)
    actual = []

    def step(command):
        actual.append(command.copy())
        return obs

    def censor(tick, camera, profile, pixels):
        return pixels if tick else np.zeros_like(pixels)

    frames = Frames(lambda _: np.full((256,256,3), 17, np.uint8), censor,
                    version='synthetic-v1', permissions={'public': ('front',)})
    host = factory('synthetic transport check', obs, step, budget=23, frames=frames)
    host.read('front', frame=0, profile='public').fill(99)
    _require(not host.read('front', frame=0, profile='public').any() and host.tick == 0, 'raw or stale image')
    host.submit(commands[:1].tolist(), frame=0)
    with host.delegate(20, frame=1) as token:
        host.submit(commands[1:21].tolist(), frame=1, lease=token)
    _require(host.owner == 'direct' and host.remaining == 2, 'missing hand-back')
    try:
        host.submit(commands[21:].tolist(), frame=21, lease=token)
    except ValueError:
        _require(host.remaining == 2, 'stale writer advanced physics')
    else:
        raise ValueError('retired lease accepted')
    host.submit(commands[21:].tolist(), frame=21)
    _require(np.all(host.read('front', frame=23, profile='public') == 17), 'old image after tick')
    _require(host.owner == 'closed' and host.tick == 23 and np.stack(actual).tobytes() == commands.tobytes(),
             'OSC transport changed shape, order, dtype or values')
    _require((frames.requests, frames.captures, frames.hits) == (3, 2, 1), 'unexpected capture accounting')
    return dict(profile=PROFILE, synthetic_ticks=host.tick, captures=frames.captures, hits=frames.hits,
                stale_write_rejected=True, physical_trials=0, policy_scores=0)


if __name__ == '__main__':
    import argparse
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('self-test',))
    parser.parse_args()
    print(json.dumps(self_test(), sort_keys=True))
