"""Two fresh renders per decision with one context per reset. Never cache a decision or an image."""
from contextlib import ExitStack
from threading import get_ident

from vla_diag_rua_online import h, need, pin


class FreshPair:
    """The original live API calls capture twice and verifies the witness against the publication.

    We keep only a context and digests. In particular the second hand-back does not need
    pre-recorded RGB. The independent judge does NOT use this class.
    """
    def __init__(self, sim, factory, render):
        self.sim, self.session = sim, sim.session
        self.factory, self.render = factory, render
        self.stack, self.renderer = ExitStack(), None
        self.thread = get_ident()
        self.state = 'new'
        self.reads = []
        self.close_ns = None

    def __enter__(self):
        need(self.state == 'new' and self.thread == get_ident() and h.valid(self.session), 'fresh session required')
        self.state = 'active'
        return self

    def __exit__(self, *exc):
        need(self.state in ('active', 'failed') and self.thread == get_ident(), 'invalid close')
        start = h.clock()
        success = self.state == 'active' and exc[0] is None
        self.state = 'closing'
        self.stack.close()
        self.renderer = None
        self.close_ns = h.clock() - start
        self.state = 'closed' if success else 'aborted'

    def capture(self):
        need(self.thread == get_ident() and self.state == 'active', 'foreign, closed or reentrant capture')
        self.state = 'reading'
        start = h.clock()
        try:
            n = len(self.reads)
            need(n < 4, 'unexpected capture')
            tick = 280 * (1 + n // 2)
            before = h.stamp(self.sim, self.session, tick, self.sim.chain, 'supervisor')
            if n == 0:
                self.renderer = self.stack.enter_context(self.factory())
            need(self.renderer is not None, 'missing renderer')
            pair = self.render(self.renderer)
            need(type(pair) is tuple and len(pair) == 2 and all(type(b) is bytes and len(b) == h.SIZE for b in pair)
                 and pair[0] != pair[1], 'invalid views')
            need(h.stamp(self.sim, self.session, tick, before['chain'], 'supervisor') == before, 'capture drift')
            record = dict(boundary=pin(before), tick=tick, rgb=list(map(h.sha, pair)))
            if n % 2:
                need(all(self.reads[-1][k] == v for k, v in record.items()), 'witness disagrees')
            self.reads.append(dict(record, created=n == 0, ns=h.clock()-start))
            self.state = 'active'
            return pair
        except BaseException:
            self.state = 'failed'
            raise

    def evidence(self):
        need(self.state == 'closed' and len(self.reads) in (2, 4), 'unclosed or partial witness')
        return dict(productions=self.reads, close_ns=self.close_ns, hits=0)


def verify_camera(row):
    doc, cam = row['receipt'], row['camera']
    reads = cam['productions']
    close = cam['close_ns']
    need(set(cam) == {'productions', 'close_ns', 'hits'} and type(cam['hits']) is int and cam['hits'] == 0
         and type(close) is int and close > 0 and type(reads) is list and len(reads) == 2*len(doc['decisions'])
         and row['elapsed_ns'] >= row['reset_ns'] + doc['wall_ns'] + doc['judge_ns'] + close,
         'unbilled close, cache hit or missing production')
    for i, d in enumerate(doc['decisions']):
        used = 0
        for j in (2*i, 2*i+1):
            r = reads[j]
            need(type(r['ns']) is int and r['ns'] > 0 and pin(r) == pin(dict(boundary=d['boundary'], tick=d['tick'],
                 rgb=d['rgb'], created=j == 0, ns=r['ns'])), 'unmatched production')
            used += r['ns']
        need(used <= d['camera_ns'], 'production outside camera budget')
    return sum(d['camera_ns'] for d in doc['decisions']) + close
