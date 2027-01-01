"""Only synthetic timer futures; no policies or physical episodes."""
from concurrent.futures import Future
from pathlib import Path
from threading import Event,Thread
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_host_jitter as m


class Waiter(unittest.TestCase):
    def test_rank_and_edges(self):
        self.assertEqual(m.distribution(range(1,21)),dict(n=20,p50_ns=10,p95_ns=19,max_ns=20))
        self.assertTrue(m.summary([5_000_000]*19+[14_999_999])['candidate'])
        self.assertFalse(m.summary([5_000_000]*19+[15_000_000])['candidate'])
        self.assertFalse(m.summary([5_000_001]*20)['candidate'])
        for x in ([],[-1],[False]):
            with self.assertRaises(ValueError):
                m.summary(x)

    def test_order_and_panel(self):
        doc = [dict(path=k,lag_ns=[1]*m.N) for k in 'ABBA']
        doc[2]['lag_ns'][21] = m.LIMIT
        r = m.score(doc)
        self.assertEqual(r['waiter_only'],dict(A=True,B=False))
        self.assertEqual(r['combined']['B']['pending']['outside_ns_budget'],1)
        self.assertIsNone(r['physical_eligible'])
        with self.assertRaises(ValueError):
            m.score(doc[1:])
        with self.assertRaises(ValueError):
            m.score([doc[1],*doc[1:]])

    @unittest.skipUnless(sys.platform=='win32','Windows timer test')
    def test_callback_lifetime(self):
        f = Future()
        with m.Timer() as t:
            deadline = m.clock()+5_000_000
            self.assertFalse(t.until(deadline,f))
            self.assertGreaterEqual(m.clock(),deadline)
            f.set_result(None)
            self.assertTrue(t.until(m.clock()+2_000_000_000,f))
            self.assertFalse(t.until(m.clock()-1,f))
            pending = Future()
            self.assertFalse(t.until(m.clock()+1_000_000,pending))
        pending.set_result(None)
        with self.assertRaises(ValueError):
            t.until(m.clock()+1_000_000)

    @unittest.skipUnless(sys.platform=='win32','Windows timer test')
    def test_early_reply_and_race(self):
        event = Event()
        class Signalled(Future):
            def add_done_callback(self,fn):
                super().add_done_callback(fn)
                event.set()
        with m.Timer() as t:
            pending = Signalled()
            deadline = m.clock()+2_000_000_000
            result = []
            thread = Thread(target=lambda:result.append(t.until(deadline,pending)))
            thread.start()
            self.assertTrue(event.wait(1))
            with self.assertRaisesRegex(ValueError,'one waiter'):
                t.until(deadline,None)
            pending.set_result('ready')
            thread.join(1)
            self.assertEqual(result,[True])
            self.assertLess(m.clock(),deadline)


if __name__=='__main__':
    unittest.main()
