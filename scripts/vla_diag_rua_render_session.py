"""One trusted renderer lease per reset, with a strictly shorter pixel lifetime.

The host pauses physics and owns live(), the independent image commitment,
and the renderer context. A cache hit is never an independent second image.
"""
from contextlib import ExitStack
from threading import get_ident
from time import perf_counter_ns

if __package__:
    from .vla_diag_rua_return_camera import ReturnCamera, Commitment, digest, need
else:
    from vla_diag_rua_return_camera import ReturnCamera, Commitment, digest, need


class RenderSession:
    """Consume two reads per hand-back. The producer returns immutable front/wrist RGB bytes."""
    def __init__(self, session, factory, render, *, persistent=False, share=False, clock=perf_counter_ns):
        need(digest(session) and type(persistent) is type(share) is bool, 'invalid session or mode')
        self.session, self.factory, self.render = session, factory, render
        self.persistent, self.share, self.clock = persistent, share, clock
        self._stack, self._camera = ExitStack(), ReturnCamera(1)
        self._renderer, self._tick, self._owner = None, -1, get_ident()
        self._active, self._reading, self._entered = False, False, False
        self.calls = []
        self.close_ns = None

    def __enter__(self):
        need(not self._entered and self._owner==get_ident(),'new renderer session required')
        self._entered = self._active = True
        return self

    def __exit__(self, *exc):
        need(self._owner==get_ident() and self._entered and self.close_ns is None and not self._reading,
             'close on owning thread, outside a read')
        start = self.clock()
        self._active = False
        self._camera.retire(self.session)
        self._stack.close()
        self._renderer = None
        self.close_ns = self.clock()-start

    def read(self, expected, live):
        need(self._active and self._owner==get_ident() and not self._reading,'inactive or reentrant call')
        need(type(expected) is Commitment and expected.origin.session==self.session and
             expected.origin.tick>self._tick and expected.origin.role=='supervisor','foreign or stale return')
        start = self.clock()
        created = reads = 0
        self._reading = True

        def produce():
            nonlocal created, reads
            stamp = live()
            need(stamp==expected.origin,'moved before production')
            reads += 1
            if not self.persistent:
                created += 1
                with self.factory() as renderer:
                    pair = self.render(renderer)
            else:
                if self._renderer is None:
                    created += 1
                    self._renderer = self._stack.enter_context(self.factory())
                    need(self._renderer is not None,'invalid renderer')
                pair = self.render(self._renderer)
            return stamp,pair
        try:
            first,hit = self._camera.read(expected,live,produce)
            need(not hit,'missing current production')
            if not self.share:
                need(self._camera.retire(self.session)==1,'missing witness')
            pair,hit = self._camera.read(expected,live,produce)
            need(hit is self.share and pair==first and self._camera.retire(self.session)==1,
                 'wrong reuse, changed pair or missing return')
            self._tick = expected.origin.tick
            self.calls.append(dict(tick=self._tick,created=created,produced=reads,hit=hit,ns=self.clock()-start))
            return pair
        except BaseException:
            self._active = False  # uncertain capture consumes the lease; no implicit recapture
            raise
        finally:
            self._reading = False
