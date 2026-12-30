"""Bounded trusted-host cache for an ordered, post-permission front/wrist pair.

The caller owns the pause on the simulator, the live boundary and the independent
producer commitment. These identities must never come from the decision worker.
"""
from collections import OrderedDict
from dataclasses import dataclass
from hashlib import sha256
import re
from threading import RLock

SIZE = 256*256*3


def need(ok, why):
    if not ok:
        raise ValueError(why)


def digest(x):
    return type(x) is str and bool(re.fullmatch('[0-9a-f]{64}',x)) and int(x,16) != 0


@dataclass(frozen=True, slots=True)
class Boundary:
    session: str
    previous_grant: str
    tick: int
    state: str
    applied_chain: str
    role: str
    publication_profile: str

    def __post_init__(self):
        need(type(self.tick) is int and self.tick >= 0 and type(self.role) is str and
             self.role in ('direct','skill','supervisor') and all(digest(k) for k in
             (self.session,self.previous_grant,self.state,self.applied_chain,self.publication_profile)),
             'missing or invalid capture boundary')


@dataclass(frozen=True, slots=True)
class Commitment:
    origin: Boundary
    ordered_rgb: tuple[str,str]

    def __post_init__(self):
        need(type(self.origin) is Boundary and type(self.ordered_rgb) is tuple and len(self.ordered_rgb)==2
             and all(digest(k) for k in self.ordered_rgb) and self.ordered_rgb[0]!=self.ordered_rgb[1],
             'expected separate front and wrist commitments')

    def confirm(self, source, views):
        need(type(source) is Boundary and source == self.origin, 'wrong capture producer')
        need(type(views) is tuple and len(views)==2 and all(type(v) is bytes and len(v)==SIZE for v in views)
             and tuple(sha256(v).hexdigest() for v in views)==self.ordered_rgb,'unverified camera pair')


class ReturnCamera:
    """A small reference host, not a global service. No concurrent simulation steps during read.

    live() -> Boundary; producer() -> (Boundary, (front_bytes, wrist_bytes)).
    Serialize a pair as one unit. Callbacks must not wait for other users of this cache.
    The owner must retire(session) before recycling a slot and never reuse a session ID.
    """
    def __init__(self, capacity=8):
        need(type(capacity) is int and capacity>0, 'positive capacity required')
        self._capacity = capacity
        self._cache = OrderedDict()
        self._lock = RLock()
        self._reading = False

    def read(self, expected, live, producer):
        need(type(expected) is Commitment, 'trusted pair commitment required')
        key = expected.origin
        with self._lock:
            need(not self._reading, 'reentrant read')
            self._reading = True
            try:
                before = live()
                need(type(before) is Boundary and before == key, 'stale or unauthorized boundary')
                hit = key in self._cache
                source, views = self._cache[key] if hit else producer()
                expected.confirm(source,views)
                after = live()
                need(type(after) is Boundary and after == key, 'moved during delivery')
                # Publish only after both checks. A mismatch is not permission to recapture.
                self._cache[key] = (source,views)
                self._cache.move_to_end(key)
                if len(self._cache)>self._capacity:
                    self._cache.popitem(last=False)
                return views, hit
            finally:
                self._reading = False

    def retire(self,session):
        need(digest(session),'invalid session')
        with self._lock:
            need(not self._reading,'retire during read')
            keys = [k for k in self._cache if k.session==session]
            for k in keys:
                del self._cache[k]
            return len(keys)
