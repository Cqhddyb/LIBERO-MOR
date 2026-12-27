from pathlib import Path
import sys
import unittest

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]/'scripts'))
import vla_diag_rua_fixture as f


class Long(unittest.TestCase):
    def setUp(self):
        self.obs = dict(zip(f.INPUTS[2:], (np.zeros(3), np.array([0.,0.,0.,1.]), np.zeros(2)), strict=True))
        self.seen = []
        self.u = f.synthetic()

    def step(self, action):
        self.seen.append(action.copy())
        return self.obs

    def command(self, budget=561, step=None):
        return f.FixtureCommandWindow('test', self.obs, step or self.step, budget=560,
                                      clock=lambda:len(self.seen), wall_ns=budget)

    def drive(self, host, end, writer='direct'):
        for t in range(host.tick, end, 20):
            ticket = host.issue(writer, min(20, end-t), frame=t)
            self.assertEqual(host.submit(ticket, self.u[t:min(end,t+20)].tolist())['status'], 'completed')

    def test_no_legacy_expansion(self):
        self.assertEqual(f.Hybrid('test', self.obs, self.step).remaining, 280)
        with self.assertRaises(ValueError):
            f.Hybrid('test', self.obs, self.step, budget=560)
        with self.assertRaises(ValueError):
            f.CommandWindow('test', self.obs, self.step, budget=560, wall_ns=101)
        for n in (False, 280, 559, 560., 561):
            with self.assertRaises(ValueError):
                f.FixtureHybrid('test', self.obs, self.step, budget=n)
        self.assertEqual(self.seen, [])

    def test_fidelity(self):
        self.assertTrue(np.signbit(self.u[279, 6]))
        self.assertFalse(np.signbit(self.u[280, 6]))
        rows = [f.audit(self.u, p) for p in f.PATHS]
        self.assertEqual([r['returned'] for r in rows], [0, 14, 14, 28])
        self.assertEqual([r['actionable'] for r in rows], [0, 13, 14, 27])
        for row in rows:
            self.assertEqual(row['commands'], f.action_hash(self.u))
            self.assertEqual(row['first'], f.action_hash(self.u[:280]))
            self.assertEqual(row['spent_rejections'], 28)
            self.assertEqual(row['declaration'], 'not_received')

    def test_lease_crosses_boundary_without_reset(self):
        h = f.FixtureHybrid('test', self.obs, self.step)
        for t in range(0, 270, 20):
            h.submit(self.u[t:min(t+20,270)].tolist(), frame=t)
        with h.delegate(20, frame=270) as token:
            h.submit(self.u[270:280].tolist(), frame=270, lease=token)
            self.assertEqual((h.tick, h.owner, h.remaining), (280, 'skill', 280))
            with self.assertRaises(ValueError):
                h.submit(self.u[280:281].tolist(), frame=280)
            h.submit(self.u[280:290].tolist(), frame=280, lease=token)
        with self.assertRaises(ValueError):
            h.submit(self.u[290:291].tolist(), frame=290, lease=token)
        self.assertEqual((len(self.seen), h.owner, h.remaining), (290, 'direct', 270))
        self.assertTrue(h.events[0]['can_act'])

    def test_wall_does_not_restart_at_second_skill(self):
        h = self.command(283)
        self.drive(h, 280)
        ticket = h.issue('skill', 20, frame=280)
        reply = h.submit(ticket, self.u[280:300].tolist())
        self.assertEqual((reply['status'], reply['executed'], h.tick), ('expired', 3, 283))
        self.assertEqual(h.grants[-1]['reason'], 'timeout')
        self.assertTrue(h.grants[-1]['physical_can_act'])
        self.assertFalse(h.availability()['can_issue'])
        with self.assertRaises(ValueError):
            h.submit(ticket, self.u[280:300].tolist())
        self.assertEqual(len(self.seen), 283)

    def test_unknown_after_delegate_does_not_grant_a_retry(self):
        def uncertain(u):
            if len(self.seen) == 281:
                self.seen.append(u.copy())
                raise TimeoutError('lost acknowledgement')
            return self.step(u)
        h = self.command(step=uncertain)
        self.drive(h, 280)
        ticket = h.issue('skill', 4, frame=280)
        with self.assertRaises(TimeoutError):
            h.submit(ticket, self.u[280:284].tolist())
        self.assertEqual(h.status(ticket)['acknowledged'], 1)
        self.assertIsNone(h.status(ticket)['executed'])
        self.assertFalse(h.grants[-1]['returned'])
        self.assertFalse(h.availability()['can_issue'])
        with self.assertRaises(ValueError):
            h.issue('direct', 1, frame=h.tick)
        self.assertEqual(len(self.seen), 282)

    def test_invalid_block_is_not_partially_applied(self):
        h = self.command()
        self.drive(h, 280, 'skill')
        bad = self.u[280:300].tolist()
        bad[-1][-1] = float('nan')
        ticket = h.issue('direct', 20, frame=280)
        self.assertEqual(h.submit(ticket, bad)['status'], 'invalid')
        self.assertFalse(h.availability()['can_issue'])
        self.assertEqual(len(self.seen), 280)

    def test_neither_overshoot_nor_reset(self):
        h = self.command()
        self.drive(h, 559)
        for frame, count in ((0,1), (280,1), (559,2)):
            with self.assertRaises(ValueError):
                h.issue('skill', count, frame=frame)
        self.drive(h, 560, 'skill')
        self.assertEqual(h.availability()['physical_ticks_left'], 0)
        self.assertFalse(h.grants[-1]['physical_can_act'])
        self.assertEqual(len(self.seen), 560)

    def test_terminal_answer_uses_original_deadline(self):
        extra = [0]
        frames = f.Frames(lambda name:np.zeros((256,256,3),np.uint8), lambda t,c,p,x:x,
                          version='v', permissions={'public':('front',)})
        h = f.FixtureDeclarationWindow('test', self.obs, self.step, budget=560, wall_ns=562,
                clock=lambda:len(self.seen)+extra[0], frames=frames, cameras=('front',), profile='public')
        self.drive(h, 280)
        with self.assertRaises(ValueError):
            h.begin_declaration(frame=280)
        self.drive(h, 560, 'skill')
        token, _ = h.begin_declaration(frame=560)
        extra[0] = 2
        reply = h.finish_declaration(token, 'DONE')
        self.assertEqual(reply['status'], 'reply_expired')
        self.assertIsNone(reply['choice'])
        with self.assertRaises(ValueError):
            h.finish_declaration(token, 'FAILED')

    def test_bad_tape(self):
        for u in (self.u[:280], self.u.astype(float), self.u[:, :6], self.u*2):
            with self.assertRaises(ValueError):
                f.audit(u, 'SD')
