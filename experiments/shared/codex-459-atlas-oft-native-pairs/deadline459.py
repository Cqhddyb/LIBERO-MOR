"""Fail closed on stale device checks and blocked native pipes, including during load.

The authority supplies a separate permission probe (both leases, live policy and STOP),
a cheap local stop check and an idempotent interrupt for just the owned child handles.
No process spawning, reservation or retry happens here.
"""
from threading import Event, Lock, Thread
from time import monotonic


class Deadline:
    def __init__(self, ttl, initial, freshness, now=monotonic):
        if not (0 < freshness <= initial <= ttl < float('inf')):
            raise ValueError('bad deadline')
        self.clock = now
        self.lock = Lock()
        t = now()
        self.until = t+ttl
        self.progress = t+initial
        self.freshness = freshness
        self.checked = t
        self.failure = None

    def _require(self, t):
        if not self.failure:
            if not self.checked <= t < self.until:
                self.failure = 'service deadline or clock reversal'
            elif t >= self.progress:
                self.failure = 'stalled exchange'
            elif t-self.checked >= self.freshness:
                self.failure = 'stale permission check'
        if self.failure:
            raise TimeoutError(self.failure)

    def check(self, allowance=None):
        with self.lock:
            t = self.clock()
            self._require(t)
            if allowance is not None:
                if not 0 < allowance < float('inf'):
                    raise ValueError('bad progress interval')
                self.progress = min(self.until,t+allowance)

    def confirm(self, started):
        with self.lock:
            t = self.clock()
            self._require(t)
            if not self.checked <= started <= t:
                self.failure = 'stale probe'
                raise TimeoutError(self.failure)
            # A slow permission probe must not buy extra time or renew I/O progress.
            self.checked = started

    def fail(self, cause):
        with self.lock:
            self.failure = self.failure or cause


class Watchdog:
    """Use two independent threads: a blocked policy query cannot prevent cancellation."""
    def __init__(self, deadline, probe, local_check, interrupt_all, period=5, resolution=.3):
        if not 0 < resolution <= period < deadline.freshness:
            raise ValueError('bad cadence')
        self.d = deadline
        self.interrupt = interrupt_all
        self.stop = Event()
        def observe():
            begun = deadline.clock()
            if probe() is not True:
                raise ValueError('not explicitly admitted')
            deadline.confirm(begun)
        def watch():
            local_check()
            deadline.check()
        def loop(fn, delay):
            while not self.stop.wait(delay):
                try:
                    fn()
                except BaseException as exc:
                    self.cancel(type(exc).__name__)
                    return
        self.workers = [Thread(target=loop,args=(fn,delay),daemon=True)
                        for fn,delay in ((observe,period),(watch,resolution))]
        self.first = observe
        self.local_check = local_check

    def cancel(self, cause):
        self.d.fail(cause)
        self.stop.set()
        self.interrupt()

    def __enter__(self):
        self.local_check()
        self.first()
        try:
            for thread in self.workers:
                thread.start()
        except BaseException:
            self.cancel('monitor startup failed')
            raise
        return self.d

    def __exit__(self, typ, value, tb):
        if typ is not None:
            self.cancel('endpoint failed')
        self.stop.set()
        for thread in self.workers:
            thread.join(self.d.freshness)
        if typ is None:
            if any(w.is_alive() for w in self.workers):
                self.cancel('probe did not exit')
            self.local_check()
            self.d.check()
