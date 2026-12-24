import json
import unittest

import numpy as np

from tool_pace import ToolPace, parse_tool, pose_tick, public_input, TOOL_ORIGIN, BridgeError
from bridge_v2 import Bridge
from run_rua import CORE, select, verify_bridge


def observation(t=0):
    return dict(instruction='pick the object', remaining=520-t, steps=t,
                agentview_image=np.zeros((256, 256, 3), np.uint8),
                robot0_eye_in_hand_image=np.zeros((256, 256, 3), np.uint8),
                robot0_eef_pos=np.array([-.2, 0., 1.16441]), robot0_eef_quat=np.array([1., 0., 0., 0.]),
                robot0_gripper_qpos=np.array([.04, -.04]))


class TestRUA(unittest.TestCase):
    def test_pose_equals_bridge_every_tick(self):
        obs = observation()
        for cmd in ('MOVE 15 -2 -8 20 OPEN', 'MOVE 0 0 0 0 CLOSE'):
            target = parse_tool(cmd, obs)
            seen = []
            def step(action):
                current = observation()
                current['robot0_eef_pos'][0] += .01 * len(seen)
                np.testing.assert_array_equal(action, pose_tick(target, current))
                seen.append(action)
                current['robot0_eef_pos'][0] = obs['robot0_eef_pos'][0] + .01 * len(seen)
                current['robot0_eef_pos'] -= TOOL_ORIGIN
                return current
            local = dict(obs, robot0_eef_pos=obs['robot0_eef_pos']-TOOL_ORIGIN)
            bridge = Bridge('task', local, step, budget=20)
            bridge.request(dict(op='pose', xyz=target[0].tolist(), quat=target[1].tolist(), grip=target[2], steps=20))
            self.assertEqual(len(seen), 20)

    def test_whitelist_and_parser(self):
        obs = dict(observation(), task_name='SECRET', done=True, reward=1, sim='SECRET')
        payload = public_input(obs, None)
        self.assertNotIn(b'SECRET', payload)
        self.assertEqual(set(json.loads(payload.split(b'\n', 1)[0])),
                         {'position_m', 'xyzw', 'fingers_m', 'instruction', 'previous', 'remaining_ticks'})
        target = parse_tool('MOVE 0 0 -0.5 0 CLOSE', obs)
        self.assertAlmostEqual(pose_tick(target, obs)[2], -.1, places=6)
        for bad in ('MOVE 0.123 0 0 0 OPEN', 'MOVE -15.01 0 0 0 CLOSE', 'MOVE 1e1 0 0 0 CLOSE', 'MOVE 16 0 0 0 CLOSE', 'MOVE 0 0 0 90 OPEN', 'MOVE 0 0 0 0 OPEN\nSTOP', 'eval(1)', 'MOVE nan 0 0 0 OPEN'):
            with self.assertRaises(BridgeError):
                parse_tool(bad, obs)

    def test_timing_stop_and_rejection(self):
        calls = iter(['MOVE 1 0 0 0 CLOSE', 'BAD', 'STOP'])
        rt = ToolPace(lambda _: dict(text=next(calls), infer_ms=170.), 'pace_budgeted_realtime')
        actions = [rt(observation(i)) for i in range(520)]
        self.assertEqual([x['tool_ticks'] for x in rt.calls], [20, 0, 0])
        self.assertEqual([x['delay_ticks'] for x in rt.calls], [3, 3, 3])
        self.assertEqual(rt.calls[1]['hold_ticks'], 20)
        self.assertEqual(rt.calls[2]['hold_ticks'], 471)
        self.assertTrue(all(a[6] == 1 for a in actions[3:]))
        self.assertEqual(rt.episode_telemetry()['starvation_steps'], 9)

    def test_frozen_pairs(self):
        verify_bridge()
        m = json.loads((CORE/'manifest_vla_diag_core_v1.json').read_bytes())
        self.assertEqual(len(select(m, False)), 39)
        self.assertNotIn(select(m, True)[0], select(m, False))
        m['episodes'][0]['seed'] += 1
        with self.assertRaises(ValueError):
            select(m, False)

    def test_public_audit_rejects_duplicate_or_inexact_pair(self):
        import copy
        from audit_rua import summarize, TRACKS, HERE, MANIFEST_HASH
        proof = json.loads((HERE/'smoke.json').read_bytes())
        rows = []
        for r in proof['rows']:
            tel = r['pace_telemetry']
            rows.append(dict(episode_id=proof['episode_id'], track=r['track'], counts=r['counts'],
                             strict=r['score']['strict'], grasped=False, handover=r['handover'], cpu=r['cpu'],
                             latency_ms=tel['replan_latencies_ms'], wall_ms=tel['total_infer_wall_ms']))
        doc = dict(plan='unit-test', agent=proof['agent'], manifest_sha256=MANIFEST_HASH, rows=rows)
        ep = [dict(episode_id=proof['episode_id'], max_steps=220)]
        result = summarize(doc, ep, proof['agent'])
        self.assertEqual(result['tracks'][TRACKS[1]]['delay_ticks'], 64)
        for key in ('duplicate', 'inexact', 'missing', 'handover', 'physics'):
            bad = copy.deepcopy(doc)
            if key == 'duplicate':
                bad['rows'].append(bad['rows'][0])
            elif key == 'inexact':
                bad['rows'][1]['cpu']['terminal_state_exact'] = False
            elif key == 'missing':
                bad['rows'].pop()
            elif key == 'handover':
                bad['rows'][1]['handover'] = 'different'
            else:
                bad['rows'][1]['counts']['delay_ticks'] += 1
            with self.assertRaises(ValueError):
                summarize(bad, ep, proof['agent'])
