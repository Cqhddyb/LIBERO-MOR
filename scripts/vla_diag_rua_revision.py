"""Instruction lineage for the trusted host, separate from ownership and action tickets.

A newly authorized writer can still submit an old plan. Stamp a response with the
revision at *request* time, not response or dequeue time. Check before dispatch;
append only confirmed applied ticks to the independent recount. Do not trust a
revision supplied by the policy. This helper does not authenticate sensor data,
revoke in-flight device commands or infer intent from command bytes.
"""
from __future__ import annotations

import hashlib
import json

VERSION = 'rua-instruction-origin-v1'


def _text(value):
    if type(value) is not str or not value.strip():
        raise ValueError('nonempty host identifier or instruction required')
    return value


def stamp(episode, instruction, *, after=0, previous=None):
    """Immutable request origin. `after` is the number of completed control ticks."""
    if type(after) is not int or after < 0 or (after == 0) != (previous is None):
        raise ValueError('invalid revision boundary')
    if previous is not None and not _digest(previous):
        raise ValueError('invalid previous revision')
    payload = [VERSION, _text(episode), _text(instruction), after, previous]
    return hashlib.sha256(json.dumps(payload, separators=(',', ':')).encode()).hexdigest()


def _digest(value):
    return type(value) is str and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


def require_current(expected, origin):
    """Call before issuing a ticket; split blocks before a registered boundary."""
    if not _digest(expected) or not _digest(origin) or expected != origin:
        raise ValueError('stale or unbound plan')


def recount(episode, updates, spans, horizon):
    """Audit confirmed command origins, including faults. Do not score missing ticks.

    `updates` is the independent ordered list [[after, instruction], ...], with
    initial instruction at 0. `spans` is [[first_tick, last_tick, origin], ...],
    one-based, inclusive. An old span crossing an update is counted only from
    the first affected tick. Unknown or not-yet-issued stamps are invalid.
    """
    if type(horizon) is not int or horizon < 1 or type(updates) is not list or not updates or type(spans) is not list:
        raise ValueError('missing horizon or history')
    changes = {}
    last, current = -1, None
    for item in updates:
        if type(item) is not list or len(item) != 2:
            raise ValueError('bad instruction record')
        t, text = item
        if type(t) is not int or not last < t < horizon:
            raise ValueError('unordered update')
        current = stamp(episode, text, after=t, previous=current)
        changes[t+1] = current
        last = t
    tick = 1
    active, previous = None, set()
    stale, first_fresh, old = [], [], 0
    for span in spans:
        if type(span) is not list or len(span) != 3:
            raise ValueError('bad applied record')
        begin, end, origin = span
        if (type(begin) is not int or type(end) is not int or not _digest(origin)
                or begin != tick or not begin <= end <= horizon):
            raise ValueError('out of order or unbound history')
        while tick <= end:
            if tick in changes:
                active = changes[tick]
                previous.add(active)
                first_fresh.append(None)
            if origin not in previous:
                raise ValueError('unknown or future plan')
            if origin != active:
                old += 1
                if stale and stale[-1][1]+1 == tick:
                    stale[-1][1] = tick
                else:
                    stale.append([tick,tick])
            elif first_fresh[-1] is None:
                first_fresh[-1] = tick
            tick += 1
    if tick != horizon+1:
        raise ValueError('unconfirmed tail')
    return dict(stale_ticks=old, stale_intervals=stale, first_current=first_fresh)


class Schedule:
    """Host-only guard for a known update schedule and a single CommandWindow.

    The host supplies the current text to the worker and retains the stamp on
    the request and on every buffered command. Do not reveal future updates.
    The original CommandWindow remains responsible for ownership and clocks.
    """
    def __init__(self, window, episode, updates):
        if window.tick != 0 or type(updates) is not list or not updates:
            raise ValueError('start before the first tick')
        self._window = window
        self._horizon = window.availability()['physical_ticks_left']
        events = []
        previous = None
        for event in updates:
            if type(event) is not list or len(event) != 2:
                raise ValueError('bad instruction record')
            t, text = event
            if type(t) is not int or t >= self._horizon or (events and t <= events[-1][0]):
                raise ValueError('bad revision boundary')
            previous = stamp(episode, text, after=t, previous=previous)
            events.append((t,text,previous))
        self._events = tuple(events)

    def current(self):
        """Return (text, request stamp, maximum ticks until the next boundary)."""
        frame = self._window.tick
        limit = self._horizon
        if not 0 <= frame < limit:
            raise ValueError('outside physical episode')
        for after,text,source in reversed(self._events):
            if frame >= after:
                return text,source,limit-frame
            limit = after
        raise ValueError('missing initial instruction')

    def issue(self, writer, count, *, frame, origin):
        """Reject stale plans and unsplit blocks before reserving a new action ticket."""
        if type(frame) is not int or frame != self._window.tick:
            raise ValueError('wrong host frame')
        _,current,left = self.current()
        require_current(current,origin)
        if type(count) is not int or not 1 <= count <= left:
            raise ValueError('split before the instruction changes')
        return self._window.issue(writer,count,frame=frame)
