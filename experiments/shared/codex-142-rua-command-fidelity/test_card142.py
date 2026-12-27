from copy import deepcopy
import unittest
from pathlib import Path
import tempfile

import numpy as np

import card142 as c


class ReceiptAnalysis(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pilots = c.pilots()

    def test_nominal_reference_not_duplicated(self):
        groups = self.pilots
        observations = {m:[r['physical'] for r in v] for m,v in groups.items()}
        result = c.split(range(4),observations,groups)
        self.assertEqual((result['paths'],result['routes']),(4,1))
        self.assertEqual(result['target_held_once_per_route_and_condition']['f32'],dict(normal=0,blocked=1))
        self.assertEqual(result['transport']['q127']['grants'],12)
        self.assertEqual(result['transport']['q7']['actionable_returns'],8)
        self.assertEqual(result['transport']['q7']['motion_values'],6720)

    def test_invalid_branch_combinations(self):
        self.assertRaises(ValueError,c.summary,{m:[] for m in c.ARMS})
        rows = deepcopy(self.pilots['q7'])
        row = rows[1]
        row['physical']['prefixes']['240'][0] = '0'*64
        row['replay'] = c.sha(c.encode(row['physical']))
        self.assertRaises(ValueError,c.run.check_group,0,'q7',rows)
        self.assertRaises(ValueError,c.run.check_group,1,'q7',self.pilots['q7'])

    def test_wrong_metric_not_accepted(self):
        for field in ('strict','tolerant'):
            data = deepcopy(c.run.original(0))
            event = data['process']['terminal' if field=='strict' else 'quality']
            event[field] = not event[field]
            self.assertRaises(ValueError,c.events,0,data)

    def test_cancellation_does_not_hide_turnover(self):
        self.assertEqual(c.changes([(True,False),(False,True)]),dict(n=2,before=1,after=1,lost=1,gained=1))
        self.assertRaises(ValueError,c.changes,[(True,None)])

    def test_recompute_post_transport_fault(self):
        raw = np.zeros((280,7),np.float32)
        raw[:,6] = -1
        raw[:,0] = 0.09
        wire = c.run.transport(raw,'q7')
        out = wire.copy()
        out[220:240,6] = 1
        h = c.run.command_hash
        record = dict(servo=h(raw),residual=c.run.residual(raw,wire,'q7'),physical=dict(
            applied=h(out),requested=h(wire),changed=list(range(221,241)),
            prefixes={str(k):[h(out[:k]),'state'] for k in (140,220,240)}))
        c.verify_streams(dict(fault=True),record,'q7',raw,wire)
        self.assertRaises(ValueError,c.verify_streams,dict(fault=False),record,'q7',raw,wire)
        wire[12,0] = 0.
        self.assertRaises(ValueError,c.verify_streams,dict(fault=True),record,'q7',raw,wire)
        with tempfile.TemporaryDirectory() as tmp:
            self.assertRaises(ValueError,c.verify_run,Path(tmp))

    def test_no_double_counted_opportunity(self):
        groups = self.pilots
        observations = deepcopy({m:[r['physical'] for r in v] for m,v in groups.items()})
        observations['q7'][3]['mask'] = 1 if observations['q7'][2]['mask']!=1 else 2
        self.assertRaises(ValueError,c.split,range(4),observations,groups)


class FrozenTransport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.card = c.check()

    def test_paired_outcomes_not_just_means(self):
        self.assertEqual(self.card['ledger'],'0deeea44b57c724784f252c9555aebdb30f1d20955fcf0247520a647b50bc786')
        self.assertEqual((self.card['continuous_reused'],self.card['calibration_replays'],
                          self.card['precision_replays'],self.card['new_agent_calls']),(80,4,160,0))
        for split,n in [('dev',4),('transfer',16)]:
            block = self.card[split]
            self.assertEqual((block['routes'],block['paths']),(n,4*n))
            for held in block['target_held_once_per_route_and_condition'].values():
                self.assertEqual(held,dict(normal=0,blocked=n))
            for condition,arms in block['by_condition'].items():
                count = 0 if condition=='blocked_retract' else n
                for metrics in arms.values():
                    for event,expected in [('strict',count),('tolerant',count),('grasp',n),('other_run3',0)]:
                        self.assertEqual(metrics[event],dict(n=n,before=expected,after=expected,lost=0,gained=0))

    def test_nontrivial_error_and_closed_loop_response(self):
        for split,n in [('dev',16),('transfer',64)]:
            modes = self.card[split]['transport']
            for m,v in modes.items():
                self.assertEqual((v['grants'],v['actionable_returns'],v['ticks']),(3*n,2*n,280*n))
                self.assertEqual(v['state_stream_changed'],n)
                self.assertEqual(v['servo_differs_from_continuous'],n)
                self.assertEqual(v['changed_ticks'],270*n)
                self.assertTrue(0 < v['rmse'] < v['max_abs'] <= .5/c.SCALES[m]+1e-7)
            self.assertGreater(modes['q7']['rmse'],modes['q127']['rmse'])


if __name__=='__main__':
    unittest.main()
