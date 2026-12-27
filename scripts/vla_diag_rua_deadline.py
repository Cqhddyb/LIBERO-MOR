"""Optional wall-budget and one-shot receipt layer for the trusted Atlas control host.

Start before the first sensor request. Never give the agent the host, clock,
lease, or callbacks. A ticket is scoped to a single in-memory session; it is
not a durable recovery record. Missing status is never permission to resend.
"""
from __future__ import annotations

from contextlib import contextmanager, nullcontext
from secrets import token_hex
from threading import Lock
from time import monotonic_ns

if __package__:
    from .vla_diag_rua_hybrid import Hybrid, MAX_BLOCK
else:
    from vla_diag_rua_hybrid import Hybrid, MAX_BLOCK

VERSION = 'atlas-one-shot-wall-v1'


def require(ok,message):
    if not ok:
        raise ValueError(message)


class WallDeadline(ValueError):
    """A host deadline, not a missing frame, invalid command or simulator fault."""


class CommandWindow:
    """One evaluator-controlled episode. Time is checked at each single-tick admission."""
    _host_type = Hybrid

    def __init__(self,instruction,initial,step,*,budget,wall_ns,frames=None,clock=monotonic_ns):
        require(type(wall_ns) is int and wall_ns>0 and callable(clock),'invalid wall budget')
        self._clock = clock
        self._last = self._clock()
        require(type(self._last) is int and self._last>=0,'invalid initial clock')
        self._started = self._last
        self._physical_end = None
        self._cut = self._last+wall_ns
        self._host = self._host_type(instruction,initial,step,budget=budget,frames=frames)
        self._mutex = Lock()
        self._closed = False
        self._terminal = False
        self._records = {}
        self._pending = None

    @property
    def tick(self):
        return self._host.tick

    @property
    def grants(self):
        """Past physical hand-backs, never an authorization to write."""
        with self._exclusive():
            records = self._host.events
            for event in records:
                # The underlying host knows nothing about the wall budget.
                event['physical_can_act'] = event.pop('can_act')
            return records

    @contextmanager
    def _exclusive(self):
        require(self._mutex.acquire(blocking=False),'another operation in progress')
        try:
            yield
        finally:
            self._mutex.release()

    def _expired(self):
        try:
            now = self._clock()
            require(type(now) is int and now>=self._last,'non-monotonic host clock')
        except BaseException:
            self._closed = True
            self._terminal = False
            if self._pending is not None:
                self._records[self._pending].update(status='clock_error',executed=0)
                self._pending = None
            raise
        self._last = now
        return now>=self._cut

    def availability(self):
        """Current host-side budget snapshot. Admission always checks the clock again."""
        with self._exclusive():
            expired = self._expired()
            writable = not self._closed and self._host.owner=='direct' and not expired
            return dict(wall_ns_left=max(0,self._cut-self._last),physical_ticks_left=self._host.remaining,
                        can_issue=writable and self._pending is None,
                        can_submit=writable and self._pending is not None)

    def _open(self):
        require(not self._closed and self._host.owner=='direct','episode not writable')
        if self._expired():
            raise WallDeadline('episode not writable')

    def read(self,camera,*,frame,profile):
        with self._exclusive():
            self._open()
            value = self._host.read(camera,frame=frame,profile=profile)
            if self._expired():
                raise WallDeadline('sensor reply outside wall budget')
            return value

    def read_final(self,camera,*,frame,profile):
        """Read-only terminal sensor for an independent declaration, on the original clock.

        Opt in only after every physical tick has returned successfully. No new
        grant, sensor profile or deadline is created. Ordinary read stays closed.
        """
        with self._exclusive():
            require(self._terminal and self._closed and self._host.owner=='closed',
                    'no confirmed terminal observation')
            if self._expired():
                raise WallDeadline('terminal observation outside wall budget')
            value = self._host.read(camera,frame=frame,profile=profile)
            if self._expired():
                raise WallDeadline('terminal reply outside wall budget')
            return value

    def issue(self,writer,count,*,frame):
        """The trusted host chooses the writer, current frame and exact physical allowance."""
        with self._exclusive():
            self._open()
            require(self._pending is None and type(writer) is str and writer in ('direct','skill') and
                    type(frame) is int and frame==self.tick and type(count) is int and
                    1<=count<=min(MAX_BLOCK,self._host.remaining),'pending, stale or oversized request')
            ticket = token_hex(16)
            require(ticket not in self._records,'ticket collision')
            self._pending = ticket
            self._records[ticket] = dict(writer=writer,start=frame,requested=count,status='waiting',
                                         acknowledged=0,executed=None,wall_reached=None)
            return ticket

    def status(self,ticket):
        """Read-only recovery after an acknowledgement loss; no action arguments."""
        with self._exclusive():
            require(type(ticket) is str,'bad ticket')
            if ticket not in self._records:
                return dict(status='unknown',executed=None)
            return self._records[ticket].copy()

    def _claim(self,ticket):
        require(type(ticket) is str and ticket==self._pending and not self._closed,'unknown or spent ticket')
        self._pending = None
        return self._records[ticket]

    def abandon(self,ticket):
        """Close an outstanding request that never arrived. Late submissions cannot revive it."""
        with self._exclusive():
            r = self._claim(ticket)
            self._closed = True
            r.update(status='not_received',executed=0)
            r['wall_reached'] = self._expired()
            return r.copy()

    def submit(self,ticket,actions):
        with self._exclusive():
            r = self._claim(ticket)
            start,n = r['start'],r['requested']
            try:
                if self._expired():
                    self._closed = True
                    r.update(status='expired',executed=0,wall_reached=True)
                    return r.copy()
                # Snapshot the whole block before admitting any part of it.
                if type(actions) is not list or len(actions)!=n or not all(
                        type(row) is list and len(row)==7 for row in actions):
                    block = []
                else:
                    block = [row.copy() for row in actions]
                if len(block)!=n or any(len(row)!=7 or any(type(x) not in (int,float) or not -1<=x<=1
                                                           for x in row) for row in block):
                    self._closed = True
                    r.update(status='invalid',executed=0,wall_reached=self._expired())
                    return r.copy()
                grant = self._host.delegate(n,frame=start) if r['writer']=='skill' else nullcontext()
                with grant as lease:
                    for i,row in enumerate(block):
                        if self._expired():
                            if lease is not None:
                                self._host.release(lease,'timeout')
                            break
                        # Once admitted a tick can finish, even if its callback crosses the deadline.
                        self._host.submit([row],frame=start+i,lease=lease)
                count = self.tick-start
                reached = self._expired()
                self._closed = reached or not self._host.remaining
                self._terminal = not self._host.remaining and count==n
                if self._terminal:
                    self._physical_end = self._last
                r.update(status='completed' if count==n else 'expired',acknowledged=count,executed=count,
                         wall_reached=reached)
            except BaseException:
                # In particular, a backend may have moved before raising. Never infer a final count.
                self._terminal = False
                self._closed = True
                r.update(status='unknown',acknowledged=self.tick-start,executed=None)
                raise
            return r.copy()
