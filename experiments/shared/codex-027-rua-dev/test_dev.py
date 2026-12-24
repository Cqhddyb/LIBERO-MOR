import json
import unittest
import tempfile
from pathlib import Path
import numpy as np

import profiles
import audit_dev
import export_dev as ex
import supervisor as s


def obs(tick=0):
    return dict(steps=tick, remaining=280-tick, instruction='put the item in the basket',
                agentview_image=np.zeros((256, 256, 3), np.uint8),
                robot0_eye_in_hand_image=np.ones((256, 256, 3), np.uint8),
                robot0_eef_pos=np.array([.1, .2, 1.1]), robot0_eef_quat=np.array([0., 0., 0., 1.]),
                robot0_gripper_qpos=np.array([.03, -.03]))


def expert(x, text):
    k = x['steps'] % 5
    if text != x['instruction'] or x['agentview_image'].max() != 0:
        raise ValueError('Wrong instruction or masked expert')
    return np.array([0., 0., 0., 0., 0., 0., 1.]), 4-k, None if k else True


class TestProfiles(unittest.TestCase):
    def test_equal_average_different_coverage(self):
        a = {(t, i): int(t < 12) for t in range(20) for i in range(5)}
        b = {(t, i): int(i < 3) for t, i in a}
        self.assertEqual(profiles.coverage(a)['tasks_at_least_1_to_5'], [12]*5)
        self.assertEqual(profiles.coverage(b)['tasks_at_least_1_to_5'], [20, 20, 20, 0, 0])
        del a[0, 1]
        with self.assertRaises(ValueError):
            profiles.coverage(a)

    def test_mismatched_conditions(self):
        with self.assertRaises(ValueError):
            profiles.paired({'t': 1}, {'s': 1})

    def test_reconstruction_nc(self):
        report = profiles.build()
        self.assertEqual(report, json.loads((s.HERE / 'profiles.json').read_bytes()))
        self.assertEqual(report['models']['intact_zero']['quartets'], {'status': 'NC'})


class TestTools(unittest.TestCase):
    def test_no_formal_ledger(self):
        with self.assertRaises(ValueError):
            audit_dev.summarize({'formal_n': 1})

    def test_no_formal_ids(self):
        m = json.loads((s.CORE / 'manifest_vla_diag_core_v1.json').read_bytes())
        self.assertEqual(len(s.select_dev(m)), 6)
        s.select_dev(m)[0]['init_index'] = 0
        with self.assertRaises(ValueError):
            s.select_dev(m)

    def test_mask_only_changes_rgb(self):
        x = obs()
        hist = [{'tool': 'ACT', 'ticks': 20, 'reward': True}] * 5
        text, rgb = s.payload(x, hist).split(b'\n', 1)
        masked, gray = s.payload(x, hist, True).split(b'\n', 1)
        self.assertEqual(text, masked)
        self.assertNotIn(b'reward', text)
        self.assertEqual(len(json.loads(text)['previous']), 3)
        self.assertEqual(rgb, bytes(256*256*3) + b'\x01' * (256*256*3))
        self.assertEqual(gray, b'\x80' * len(rgb))
        with self.assertRaises(ValueError):
            s.payload(dict(x, done=True), [])

    def test_control_and_gray_follow_identical_expert(self):
        def query(msg):
            self.assertEqual(set(msg.split(b'\n', 1)[1]), {128})
            return dict(text='ACT', infer_ms=3.)
        for arm in ('expert', 'gray'):
            c = s.Supervisor(arm, expert, query if arm == 'gray' else None)
            for t in range(280):
                self.assertEqual(c(obs(t))[-1], 1.)
            self.assertEqual(c.counts()['expert_ticks'], 280)
            with self.assertRaises(ValueError):
                c(obs(280))

    def test_stop_reject_history_and_shadow_isolation(self):
        commands = iter(['ACT', 'STOP', 'ACT;STOP', 'ACT', 'BACKOFF', 'ACT', 'RELEASE', 'RELEASE', 'STOP', 'ACT'])
        c = s.Supervisor('live', expert, lambda m: dict(text=next(commands), infer_ms=1.))
        actions = np.stack([c(obs(t)) for t in range(280)])
        self.assertTrue((actions[:40, -1] == 1).all())
        self.assertTrue((actions[40:, -1] == -1).all())
        self.assertTrue((actions[40:60, 2] > 0).all())
        self.assertEqual(c.calls[-1]['ticks'], 200)
        self.assertEqual(c.counts()['REJECT'], 1)
        self.assertEqual(c.counts()['shadow_changes'], 4)

    def test_wrong_budget_or_latency(self):
        c = s.Supervisor('live', expert, lambda m: dict(text='ACT', infer_ms=float('nan')))
        with self.assertRaises(ValueError):
            c(obs(1))
        with self.assertRaises(ValueError):
            c(obs())


class TestPublicRelease(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads((s.HERE / 'development.json').read_bytes())

    def test_dev_grid_and_summary(self):
        self.assertEqual(audit_dev.summarize(self.doc), self.doc['summary'])
        for row in self.doc['rows']:
            self.assertNotIn('terminal_contact_steps', row['score'])
            self.assertNotIn('terminal_disallowed', row['score'])
            self.assertIn(row['probe_events']['first_grasp_instance'],
                          (None, 'chocolate_pudding_1', 'bbq_sauce_1', 'other'))

    def test_no_duplicates_or_masked_replay_failure(self):
        self.doc['rows'][0]['cpu']['terminal_state_exact'] = False
        with self.assertRaisesRegex(ValueError, 'Clock/replay'):
            audit_dev.summarize(self.doc)
        self.doc['rows'][0] = self.doc['rows'][1]
        with self.assertRaisesRegex(ValueError, 'Dev grid'):
            audit_dev.summarize(self.doc)

    def test_pass_through_must_match_expert(self):
        r = next(row for row in self.doc['rows'] if row['arm'] == 'live' and set(row['tools']) == {'ACT'})
        r['actions_sha256'] = '0'*64
        with self.assertRaisesRegex(ValueError, 'Pass-through'):
            audit_dev.summarize(self.doc)


class TestEvidence(unittest.TestCase):
    def test_gate_no_credit_for_forwarding(self):
        arms = {arm: dict(tools={'BACKOFF': 0, 'RELEASE': 0, 'STOP': 0},
                          strict_by_probe={p: p == 's0' for p in s.PROBES}) for arm in s.ARMS}
        doc = dict(summary=arms)
        key = 'eligible_for_separate_proposal'
        self.assertFalse(audit_dev.binding_results(doc)[key])
        arms['live']['strict_by_probe']['C3b_grasp_slip'] = True
        self.assertFalse(audit_dev.binding_results(doc)[key])
        arms['live']['tools']['BACKOFF'] = 1
        self.assertTrue(audit_dev.binding_results(doc)[key])
        arms['gray']['strict_by_probe']['C3b_grasp_slip'] = True
        self.assertFalse(audit_dev.binding_results(doc)[key])
        arms['gray']['strict_by_probe']['C3b_grasp_slip'] = False
        arms['live']['strict_by_probe']['s0'] = False
        self.assertFalse(audit_dev.binding_results(doc)[key])

    def test_private_execution_trace(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            log = json.dumps([dict(start=i*s.BLOCK, tool='ACT', ticks=s.BLOCK) for i in range(14)]).encode()
            (folder / 'decisions.json').write_bytes(log)
            raw = np.zeros((s.TICKS, 7), dtype=np.float32)
            raw[:, 6] = 1.
            acts = raw.copy()
            acts[100:115, 6] = -1.
            np.savez(folder / 'actions.npz', raw=raw, executed=acts)
            row = dict(arm='expert', probe_events={'c3b_triggered': True, 'c3b_trigger_step': 100},
                       requested_sha256=ex.sha(raw.tobytes()), actions_sha256=ex.sha(acts.tobytes()),
                       calls_sha256=ex.sha(log), open_ticks=15, close_ticks=265, tools=['ACT']*14, shadow=[])
            (folder / 'result.json').write_text(json.dumps(row))
            self.assertEqual(len(ex.check_row(row, folder)), 14)
            row['probe_events']['c3b_trigger_step'] = 99
            (folder / 'result.json').write_text(json.dumps(row))
            with self.assertRaisesRegex(ValueError, 'Execution'):
                ex.check_row(row, folder)

    def test_gray_control_rejects_live_pixels(self):
        call = dict(tool='ACT', response_sha256=ex.sha(b'ACT'), infer_ms=10, rgb_sha256=ex.GRAY)
        ex.check_input(call, True)
        with self.assertRaises(ValueError):
            ex.check_input(call, False)


if __name__ == '__main__':
    unittest.main()
