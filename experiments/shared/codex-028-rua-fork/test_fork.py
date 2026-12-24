import json
import unittest

import numpy as np

import routing as r
from run_fork import check_actions


def obs(k=0):
    return dict(steps=k, remaining=300-k, instruction=r.TEXT['PLATE'],
                agentview_image=np.broadcast_to(np.arange(256, dtype=np.uint8)[None, :, None], (256, 256, 3)),
                robot0_eye_in_hand_image=np.full((256, 256, 3), 17, np.uint8),
                robot0_eef_pos=np.ones(3), robot0_eef_quat=np.ones(4), robot0_gripper_qpos=np.ones(2))


class ForkTest(unittest.TestCase):
    def test_grid(self):
        g = r.grid()
        self.assertEqual(len(g), 12)
        self.assertEqual({(s['idx'], s['init'], s['case']) for s in g.values()},
                         {(a, b, c) for a in (3, 4) for b in (3, 4) for c in r.FORKS})
        m = json.loads((r.CORE/'manifest_vla_diag_core_v1.json').read_bytes())
        m['episodes'][0]['probe'] = 'oops'
        with self.assertRaises(ValueError):
            r.grid(m)

    def test_full_queries(self):
        rows = [r.queries(x['case']) for x in r.grid().values()]
        self.assertEqual(sum(map(len, rows)), 144)
        self.assertTrue(all(len(row) == len(set(row)) for row in rows))
        self.assertEqual(sum(q in ('left', 'right', 'hold_plate', 'hold_stove') for a in rows for q, _, _ in a), 64)

    def test_message(self):
        x = obs()
        frames = np.stack([x['agentview_image'], x['robot0_eye_in_hand_image']])
        def read(m, g):
            head, data = r.packet(frames, 'left', m, g).split(b'\n', 1)
            self.assertEqual({k: v for k, v in json.loads(head).items() if v is not None},
                             {'instruction': r.QUESTIONS['left']})
            return np.frombuffer(data, dtype=np.uint8).reshape(frames.shape)
        np.testing.assert_array_equal(read(False, False), frames)
        np.testing.assert_array_equal(read(True, False)[0], frames[0, :, ::-1])
        np.testing.assert_array_equal(read(True, False)[1], frames[1])
        self.assertTrue((read(True, True) == 128).all())
        self.assertTrue((frames[0, :, 0] == 0).all())

    def test_skill_fork(self):
        for t in (20, 70):
            for force, answer, expected in [(None, 'STOVE', 'STOVE'), (None, 'STOVE!', 'PLATE'),
                                            ('PLATE', 'STOVE', 'PLATE'), ('STOVE', 'PLATE', 'STOVE')]:
                texts, seen = [], []
                def step(x, text):
                    texts.append(text)
                    j = x['steps']%5
                    return np.zeros(7), 4-j, None if j else True
                def query(payload):
                    seen.append(payload)
                    return dict(text=answer, infer_ms=2)
                ctrl = r.Fork(dict(t=t, base='PLATE', primary='left'), step, query, force)
                for i in range(300):
                    ctrl(obs(i))
                self.assertEqual(texts, [r.TEXT['PLATE']]*t+[r.TEXT[expected]]*(300-t))
                self.assertEqual(len(seen), int(force is None))
                if answer.endswith('!'):
                    self.assertEqual(ctrl.call['answer'], 'REJECT')

    def test_bans_extra(self):
        ctrl = r.Fork(dict(t=20, base='PLATE', primary='left'), None, None)
        with self.assertRaises(ValueError):
            ctrl(dict(obs(), success=True))
        with self.assertRaises(ValueError):
            ctrl(obs(20))

    def test_grip_override(self):
        site = dict(t=70, case='slip')
        raw = np.ones((300, 7), np.float32)
        actions = raw.copy()
        actions[62:77, 6] = -1
        row = dict(executed=r.sha(actions.tobytes()), events=dict(c3b_triggered=True, c3b_trigger_step=62))
        self.assertNotEqual(check_actions(site, row, raw, actions)['prefix'], r.sha(raw[:70].tobytes()))
        actions[77, 6] = -1
        row['executed'] = r.sha(actions.tobytes())
        with self.assertRaises(ValueError):
            check_actions(site, row, raw, actions)


class AuditTest(unittest.TestCase):
    def test_projection_and_contact(self):
        from audit_fork import truth
        s = dict(columns=[130, 73], contact=[3, 3, 3])
        self.assertEqual([truth(s, 'left', b) for b in [False, True]], ['STOVE', 'PLATE'])
        self.assertEqual(truth(s, 'hold_plate', False), 'PLATE')
        self.assertEqual(truth(dict(contact=[3, 0, 3]), 'hold_plate', False), 'STOVE')
        self.assertIsNone(truth(dict(columns=[50, 55]), 'left', True))

    def test_ability_not_same_as_choice(self):
        from audit_fork import bind, evaluate
        self.assertEqual(bind('NO', 'hold_plate'), 'STOVE')
        self.assertEqual(bind('NO', 'hold_stove'), 'PLATE')
        self.assertEqual(bind('PLATE', 'right'), 'STOVE')
        self.assertEqual(bind('REJECT', 'right'), 'REJECT')
        # In both branches the robot ends up at PLATE, even when told STOVE.
        scores = {'PLATE': {'strict': True}, 'STOVE': {'strict': False}}
        pair = dict(online=dict(spot={}, scores=scores, skill='STOVE'), opposite=dict(scores=scores, skill='PLATE'))
        table = {('plate', False, b): 'STOVE' for b in (False, True)}
        result = evaluate(dict(base='PLATE'), pair, table, 'plate', False)
        self.assertTrue(result['scores']['direct']['strict'])
        self.assertNotEqual(result['choices']['direct'], result['gold'])
        self.assertFalse(result['discriminates'])
