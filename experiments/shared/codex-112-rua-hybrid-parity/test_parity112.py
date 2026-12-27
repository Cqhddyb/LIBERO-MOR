import unittest

import numpy as np

import parity112 as p
from vla_diag_rua_hybrid import Frames, Hybrid, INPUTS


OBS = dict(zip(INPUTS[2:], (np.zeros(3), np.array([0, 0, 0, 1]), np.zeros(2))))
OBS['privileged'] = 'never sent'
MOVE = [[-1., -0., .12345678, 0., .987, 1., -.2]]


def build(step=lambda command: OBS, **kwargs):
    return Hybrid('move', OBS, step, **kwargs)


def pixels():
    return np.ones((256, 256, 3), np.uint8)


class Authority(unittest.TestCase):
    def test_actions_and_partial_tail(self):
        called = []
        session = build(lambda v: called.append(v) or OBS, budget=22)
        r = session.submit(MOVE, frame=0)
        self.assertEqual(set(r), {'start', 'end', 'remaining', 'writer'})
        with session.delegate(20, frame=1) as lease:
            session.submit(MOVE*20, frame=1, lease=lease)
            self.assertEqual(session.owner, 'direct')
            with self.assertRaises(ValueError):
                session.submit(MOVE, frame=21, lease=lease)
        with self.assertRaises(ValueError):
            session.submit(MOVE*2, frame=21)
        session.submit(MOVE, frame=21)
        self.assertEqual(session.owner, 'closed')
        self.assertEqual(np.stack(called).tobytes(), np.array(MOVE*22, '<f4').tobytes())
        self.assertEqual(session.events[0]['end'], 21)
        with self.assertRaises(ValueError):
            session.submit(MOVE, frame=22)

    def test_invalid_late_element_no_partial_motion(self):
        session = build()
        for x in (1.001, True, float('nan'), -float('inf'), '1'):
            with self.assertRaises(ValueError):
                session.submit(MOVE+[[x]*7], frame=0)
        for block in ([], MOVE*21, [[0]*8], [[0]*6]):
            with self.assertRaises(ValueError):
                session.submit(block, frame=0)
        self.assertEqual(session.tick, 0)

    def test_explicit_return_is_single_use(self):
        for reason in ('completed', 'failed', 'interrupted', 'timeout', 'cancelled'):
            session = build()
            with session.delegate(10, frame=0) as lease:
                session.submit(MOVE, frame=0, lease=lease)
                session.release(lease, reason)
                with self.assertRaises(ValueError):
                    session.release(lease, reason)
            self.assertEqual(session.remaining, 279)
            session.submit(MOVE, frame=1)
            self.assertEqual([e['reason'] for e in session.events], [reason])

    def test_block_cap_and_exception(self):
        session = build(budget=9)
        with self.assertRaises(ValueError), session.delegate(10, frame=0):
            self.fail('oversized lease')
        with self.assertRaises(ValueError), session.delegate(2, frame=0) as lease:
            session.submit(MOVE*3, frame=0, lease=lease)
        for failure in (TimeoutError, RuntimeError):
            with self.assertRaises(failure), session.delegate(3, frame=0):
                raise failure('before command')
        with session.delegate(1, frame=0):
            pass
        self.assertEqual([e['reason'] for e in session.events], ['budget','timeout','exception','failed'])
        self.assertEqual(session.owner, 'direct')
        self.assertEqual(session.remaining, 9)

    def test_reentrancy_foreign_grant_and_stale_frame(self):
        def step(cmd):
            with self.assertRaisesRegex(ValueError, 'concurrent'):
                session.submit(MOVE, frame=0)
            return OBS
        session, peer = build(step), build()
        with session.delegate(1, frame=0) as lease:
            with self.assertRaises(ValueError), session.delegate(1, frame=0):
                self.fail('double writer')
            with self.assertRaises(ValueError):
                session.submit(MOVE, frame=0)
            with self.assertRaises(ValueError):
                peer.submit(MOVE, frame=0, lease=lease)
            session.submit(MOVE, frame=0, lease=lease)
        with self.assertRaises(ValueError):
            session.submit(MOVE, frame=0)
        self.assertEqual((session.tick, peer.tick), (1, 0))

    def test_unknown_backend_never_retries(self):
        seen = []
        def step(cmd):
            seen.append(cmd)
            if len(seen) > 1:
                raise RuntimeError('post-step fault')
            return OBS
        session = build(step)
        with self.assertRaises(RuntimeError), session.delegate(3, frame=0) as lease:
            session.submit(MOVE*3, frame=0, lease=lease)
        self.assertEqual(session.owner, 'unknown')
        self.assertFalse(session.events[0]['returned'])
        self.assertEqual(session.events[0]['end'], 1)
        with self.assertRaises(ValueError):
            session.submit(MOVE, frame=1)
        self.assertEqual(len(seen), 2)

    def test_final_return_not_an_extra_tick(self):
        s = build(budget=1)
        with s.delegate(1, frame=0) as lease:
            s.submit(MOVE, frame=0, lease=lease)
        self.assertTrue(s.events[0]['returned'])
        self.assertFalse(s.events[0]['can_act'])
        self.assertEqual(s.owner, 'closed')


class Cameras(unittest.TestCase):
    def test_isolation_mask_copy_and_clock(self):
        def publish(tick, camera, profile, raw):
            return raw if profile == 'a' else raw*0
        def frames():
            return Frames(lambda _: pixels(), publish, version='m1', permissions={'a': ('f', 'w'), 'b': ('f',)})
        src, other = frames(), frames()
        one, two = build(frames=src), build(frames=other)
        with self.assertRaises(ValueError):
            build(frames=src)
        one.read('f', frame=0, profile='a').fill(32)
        self.assertEqual(one.read('f', frame=0, profile='a').max(), 1)
        self.assertEqual(one.read('f', frame=0, profile='b').max(), 0)
        with self.assertRaises(ValueError):
            one.read('w', frame=0, profile='b')
        two.read('f', frame=0, profile='b')
        self.assertEqual((one.tick, two.tick, src.captures, src.hits, other.hits), (0, 0, 2, 1, 0))
        one.submit(MOVE, frame=0)
        with self.assertRaises(ValueError):
            one.read('f', frame=0, profile='a')
        one.read('f', frame=1, profile='a')
        self.assertEqual((src.captures, src.hits, other.captures), (3, 1, 1))

    def test_no_raw_fallback(self):
        src = Frames(lambda _: pixels(), lambda *args: None, version='broken', permissions={'public': ('f',)})
        session = build(frames=src)
        for _ in range(2):
            with self.assertRaises(ValueError):
                session.read('f', frame=0, profile='public')
        self.assertEqual((session.tick, src.hits, src.captures), (0, 0, 2))

    def test_balanced_manifest(self):
        rows = p.parents()
        jobs = p.schedule(rows)
        for i in range(4):
            self.assertEqual(sorted(j['arm'] for j in jobs[i::4]), sorted(p.ARMS*2))
        for job in jobs:
            row = rows[job['index']]
            receipt = dict(p.expected(job, row), timing_ns=dict(wall=3, read=2, tail=1))
            p.validate(job, row, receipt)
            for field in ('states', 'raw', 'public', 'commands', 'grants', 'asked', 'remaining', 'renders'):
                with self.assertRaises(ValueError):
                    p.validate(job, row, dict(receipt, **{field: None}))

class Published(unittest.TestCase):
    def test_real_panel_and_no_extra_denominator(self):
        import card112
        result = card112.check()
        self.assertEqual(result['parent_declarations']['opportunities'], 8)
        self.assertEqual(result['totals']['steps'], 32*280)
        self.assertEqual(result['totals']['returns'], 48)
        self.assertIsNone(result['parent_declarations']['false_done_among_done']['rate'])
        self.assertEqual(result['new_model_calls'], 0)

    def test_no_unpaired_or_counter_drift(self):
        import card112
        data = p.gzip.decompress((p.HERE/'replays.jsonl.gz').read_bytes())
        rows = [p.json.loads(line) for line in data.splitlines()]
        for edit in [rows[:-1], rows[1:]+rows[:1], rows[:-1]+[rows[-2]],
                     rows[:-1]+[dict(rows[-1], hits=100)], rows[:-1]+[dict(rows[-1], grants=[])]]:
            with self.assertRaises(ValueError):
                card112.summarize(edit)

class ExternalSmoke(unittest.TestCase):
    def test_smoke_and_wrong_grip(self):
        from vla_diag_rua_hybrid import self_test
        self.assertEqual(self_test()['physical_trials'], 0)

        def faulty(text, obs, apply, **kw):
            def flipped(u):
                u[-1] *= -1
                return apply(u)
            return Hybrid(text, obs, flipped, **kw)

        with self.assertRaisesRegex(ValueError, 'transport changed'):
            self_test(faulty)
