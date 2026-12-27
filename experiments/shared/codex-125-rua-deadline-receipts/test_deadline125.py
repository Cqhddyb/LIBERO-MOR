"""Session tests use no environment or model. Exercise both writers, not just syntax."""
import unittest

import fixtures125 as fx
from vla_diag_rua_hybrid import self_test


class Deadline(unittest.TestCase):
    def window(self, step=lambda u:fx.obs(), **kw):
        kw.setdefault('clock', fx.Clock())
        return fx.CommandWindow('Budget test', fx.obs(), step, budget=20, wall_ns=20, **kw)

    def test_twenty_cases(self):
        rows = fx.synthetic()
        self.assertEqual(len(rows), 20)
        self.assertEqual(sum(r['calls'] for r in rows), 182)
        self.assertEqual(sum(r['tick'] for r in rows), 180)
        for r in rows:
            if r['case'] == 'exception':
                self.assertEqual((r['calls'], r['receipt']['acknowledged'], r['receipt']['executed']), (4,3,None))
            if r['case'] == 'cut' and r['writer'] == 'skill':
                self.assertTrue(r['grants'][0]['physical_can_act'])
                self.assertFalse(r['availability']['can_issue'])

    def test_default_clock_and_original(self):
        self.assertEqual(self_test()['synthetic_ticks'], 23)
        host = fx.CommandWindow('Real monotonic', fx.obs(), lambda u:fx.obs(), budget=1, wall_ns=10**10)
        ticket = host.issue('direct', 1, frame=0)
        self.assertEqual(host.submit(ticket, fx.actions()[:1])['executed'], 1)
        self.assertFalse(host.availability()['can_issue'])

    def test_rollover_not_allowed(self):
        a, b = self.window(), self.window()
        old, new = a.issue('skill', 2, frame=0), b.issue('direct', 2, frame=0)
        self.assertEqual(b.status(old), dict(status='unknown', executed=None))
        with self.assertRaises(ValueError):
            b.submit(old, fx.actions()[:2])
        self.assertTrue(b.availability()['can_submit'])
        self.assertEqual(b.submit(new, fx.actions()[:2])['executed'], 2)

    def test_no_deadline_refresh_and_immutable_receipts(self):
        clock = fx.Clock()
        host = self.window(clock=clock)
        clock.time = 13
        a = host.issue('direct', 4, frame=0)
        self.assertFalse(host.availability()['can_issue'])
        with self.assertRaises(ValueError):
            host.issue('skill', 1, frame=0)
        host.submit(a, fx.actions()[:4])['executed'] = 123
        host.status(a)['executed'] = 456
        self.assertTrue(host.availability()['can_issue'])
        b = host.issue('skill', 4, frame=4)
        with self.assertRaises(ValueError):
            host.submit(a, fx.actions()[:4])
        clock.time = 19
        self.assertEqual(host.submit(b, fx.actions()[:4])['executed'], 4)
        self.assertTrue(host.grants[0]['returned'])
        clock.time = 20
        with self.assertRaises(ValueError):
            host.issue('direct', 1, frame=8)
        self.assertEqual((host.status(a)['executed'], host.tick), (4,8))

    def test_tick_already_issued_is_accounted(self):
        for writer in fx.WRITERS:
            clock = fx.Clock()
            def cross(u):
                clock.time = 33
                return fx.obs()
            host = self.window(cross, clock=clock)
            result = host.submit(host.issue(writer, 2, frame=0), fx.actions()[:2])
            self.assertEqual((result['status'], result['executed'], host.tick), ('expired',1,1))
            self.assertEqual(host.availability()['wall_ns_left'], 0)

    def test_pending_clock_error_closes(self):
        clock = fx.Clock()
        clock.time = 5
        host = self.window(clock=clock)
        ticket = host.issue('direct', 1, frame=0)
        clock.time = 4
        with self.assertRaises(ValueError):
            host.availability()
        self.assertEqual(host.status(ticket)['status'], 'clock_error')
        clock.time = 6
        with self.assertRaises(ValueError):
            host.submit(ticket, fx.actions()[:1])
        self.assertFalse(host.availability()['can_issue'])

    def test_frame_and_length_types(self):
        host = self.window()
        for frame in (False, 0., -1, 1, None):
            with self.assertRaises(ValueError):
                host.issue('skill', 2, frame=frame)
        for n in (True, 0, 2., 21):
            with self.assertRaises(ValueError):
                host.issue('direct', n, frame=0)
        self.assertEqual(host.tick, 0)

    def test_nonfinite_bool_and_length(self):
        for x in (float('nan'),float('inf'),True,None,'0',-1.001):
            host = self.window()
            data = fx.actions()
            data[-1][0] = x
            r = host.submit(host.issue('direct', 20, frame=0), data)
            self.assertEqual((r['status'], host.tick), ('invalid',0))
        host = self.window()
        self.assertEqual(host.submit(host.issue('skill', 20, frame=0), fx.actions()[:19])['executed'], 0)

    def test_payload_cannot_change_midway(self):
        data, out = fx.actions(), []
        def mutate(u):
            data[-1][-1] = 1
            out.append(u.tolist())
            return fx.obs()
        host = self.window(mutate)
        host.submit(host.issue('skill', 20, frame=0), data)
        self.assertEqual(out, fx.actions())

    def test_motion_before_backend_failure(self):
        sent = []
        def broken(u):
            sent.append(u.tolist())
            return {}  # Motion accepted but sensor response unusable.
        host = self.window(broken)
        ticket = host.issue('skill', 2, frame=0)
        with self.assertRaises(KeyError):
            host.submit(ticket, fx.actions()[:2])
        self.assertIsNone(host.status(ticket)['executed'])
        self.assertEqual(host.status(ticket)['acknowledged'], 0)
        self.assertFalse(host.availability()['can_issue'])
        with self.assertRaises(ValueError):
            host.submit(ticket, fx.actions()[:2])
        self.assertEqual(sent, fx.actions()[:1])


if __name__ == '__main__':
    unittest.main()
