"""Only synthetic observations, simulated callbacks and locked public summaries; no model calls."""
import asyncio
from copy import deepcopy
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

import live_agent as a
from vla_diag_atlas_metrics import EpisodeClock


def plans():
    return {(i, j): list(a.pc.program(np.array([.03, .05]), np.array([.08, .2]), .9,
                                     [1., 0., 0., 0.], j == 'BASKET'))
            for i in a.wire.OPTIONS[0] for j in a.wire.OPTIONS[1]}


def mock_reply(packet):
    stage, _, _ = a.wire.unpack(packet)
    return dict(query=a.sha(packet), response='0'*64, ms=.0001, tokens=2,
                choice=('PUDDING', 'PLATE', 'RETRY', 'FAILED')[stage])


class Live(unittest.TestCase):
    def test_roster(self):
        self.assertEqual(len(a.source_pins()), 5)
        self.assertEqual([c.goal for c in a.PLAN], ['ar','ar','ap','ap','bp','bp','br','br'])
        self.assertEqual(len({c.key for c in a.PLAN}), 8)
        self.assertEqual(a.PLAN[0].meta([], .5), a.PLAN[3].meta([], .5))
        self.assertEqual(a.PLAN[0].meta(['CHEESE'], .5), a.PLAN[1].meta(['CHEESE'], .5))
        self.assertNotEqual(a.PLAN[0].meta(['CHEESE'], .5), a.PLAN[2].meta(['CHEESE'], .5))
        self.assertEqual(set(a.PLAN[1].meta([], .5)), {'instruction', 'history', 'stage', 'opening', 'update'})

    def test_no_fault_oracle(self):
        command = np.array([.1]*6+[-1], np.float32)
        out = np.stack([a.actuate(command, t, True) for t in range(1,281)])
        np.testing.assert_array_equal(out[:, :6], np.tile(command[:6], (280,1)))
        self.assertEqual(out[:, -1].tolist(), [-1]*220 + [1]*20 + [-1]*40)
        self.assertEqual(command[-1], -1)
        history = ['PUDDING', 'BASKET']
        for grip in (-1, 1):
            r = a.segment(plans(), history+['RETRACT'], [], grip)
            self.assertEqual([p[-1] for p in r], [int(grip == -1)]*2)
            self.assertEqual(a.segment(plans(), history+['RETRY'], [], grip), plans()['PUDDING','BASKET'][11:13])
        for h, n in ((['INVALID'],7), (['PUDDING','INVALID'],5), (history+['INVALID'],2)):
            self.assertEqual(a.segment({}, h, [2.], 1), [[2.,0]]*n)

    def test_memoization(self):
        seen, clock = {}, EpisodeClock()
        agent = a.session.Decisions(mock_reply)
        for k in (0, 1, 2, 3):
            packet = a.wire.synthetic(k)
            for reused in (False, True):
                r = agent.decide(k, packet, clock)
                r.update(opening=.5, rgb=['1'*64, '2'*64])
                self.assertIs(r['reused'], reused)
                a.session.check_decision(k, r, seen)
                wrong = deepcopy(r)
                wrong['reused'] = False
                with self.assertRaisesRegex(ValueError, 'cache'): a.session.check_decision(k, wrong, seen)
        self.assertEqual(len(clock.requests_ns), 3)  # no declaration in action time
        self.assertEqual(len(seen), 4)
        agent = a.session.Decisions(lambda packet: dict(mock_reply(packet), query='e'*64))
        with self.assertRaisesRegex(ValueError, 'different request'):
            agent.decide(0, a.wire.synthetic(0), clock)

    def test_interaction(self):
        obs = dict(robot0_eef_pos=[.2,-.1,1.1],robot0_eef_quat=[0.,0.,0.,1.],robot0_gripper_qpos=[.02,-.02])
        rec = SimpleNamespace(gripper=[], clock=EpisodeClock())
        def step(u):
            rec.gripper.append(a.actuate(u,len(rec.gripper)+1,True)[-1])
            return obs
        api = a.pc.Exam('test', obs, step, budget=280, rgb=False)
        with tempfile.TemporaryDirectory() as tmp, patch.object(a.sensor, 'observe',
                return_value={'color':np.zeros((256,256,3),np.uint8)}):
            folder = Path(tmp)
            result = asyncio.run(a.interact(a.PLAN[3], api, None, None, rec, plans(),
                                            a.session.Decisions(mock_reply), folder))
            self.assertEqual(len(result['receipts']),14)
            self.assertEqual(rec.gripper,[-1]*80+[1]*160+[-1]*40)
            self.assertEqual(api.declaration,'give_up')
            for tick in a.TICKS:
                a.check_packet(a.PLAN[3], folder, result, tick, obs)
            with self.assertRaisesRegex(ValueError,'observation'):
                a.check_packet(a.PLAN[1], folder, result, 140, obs)

    def test_no_inferred_recovery(self):
        p = dict(target_mask=0, held=[], changed=list(range(221,241)),
                 process=dict(quality={'tolerant':False}, terminal={'strict':False,'strict20':None,'other_run3':False}),
                 endpoint={'supported':{'ap': False}}, prefixes={'220':['a', 'b']})
        decisions = [dict(reply=dict(choice=x, query='same')) for x in ('PUDDING','PLATE','RETRY','DONE')]
        row = dict(goal='ap', physical=p, online=dict(decisions=decisions))
        r = a.count([row])
        self.assertEqual([r[k] for k in ('retry','injected','injected_and_target_held','false_done','strict20_defined')],
                         [1,1,0,1,0])
        other = deepcopy(row)
        other['physical']['prefixes']['220'][1] = 'x'
        other['online']['decisions'][2]['reply']['choice'] = 'RETRACT'
        pair = a.paired([other,row], 1, 220)
        self.assertEqual(pair,dict(pairs=1,matched=0,changed_choice=0,appropriate_both=0))


if __name__ == '__main__': unittest.main()
