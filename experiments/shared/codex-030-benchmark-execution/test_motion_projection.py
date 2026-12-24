from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import motion_projection as mp


class MotionProjection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prior = mp.base.project(HERE/'smoke')
        cls.repeat = mp.project(HERE/'motion_smoke','repeat')

    def test_public_rows_reproduce_private_reports(self):
        doc = json.loads(json.dumps(self.repeat))
        summary = mp.repeat_report(self.prior,doc,core=False)
        original = mp.compare_runs(HERE/'smoke',HERE/'motion_smoke')
        self.assertEqual(summary['changes'],original)
        self.assertEqual(summary['repeat']['motion']['by_probe']['s0']['episodes']['strict_without_any_path'],1)
        self.assertEqual(summary['repeat']['stages']['by_probe']['C2_rebind']['strict20_then_terminal_loss'],1)
        for forbidden in ('latencies','instruction','executed_actions','terminal_state','trace_sha256'):
            self.assertNotIn(forbidden,str(doc))

    def test_reject_absent_motion_or_unmatched_identity(self):
        with self.assertRaisesRegex(ValueError,'not recorded'):
            mp.project(HERE/'smoke','repeat')
        with self.assertRaisesRegex(ValueError,'Adapter'):
            mp.project(HERE/'motion_smoke','zero')
        with self.assertRaisesRegex(ValueError,'Expected all of Core'):
            mp.repeat_report(self.prior,self.repeat)
        with self.assertRaisesRegex(ValueError,'Three prespecified'):
            mp.changes_report(dict(schema='vla-diag-public-changes-v1',policies={'zero':self.repeat}))

    def test_missing_or_corrupt_event(self):
        d = deepcopy(self.repeat)
        d['events'].pop()
        with self.assertRaisesRegex(ValueError,'Motion events changed'):
            mp.unpack(d,'repeat')
        d = deepcopy(self.repeat)
        d['events'][0][0][1][0][2] = 40  # transport before grasp, even if the checksum is edited
        d['events_sha256'] = mp.sha([d['private_trace_commitment'],d['base']['card_sha256'],d['events']])
        with self.assertRaisesRegex(ValueError,'Transport outside lift'):
            mp.unpack(d,'repeat')

    def test_commitments_must_match_instrumentation_control(self):
        for key in ('non_timing_ledger_sha256','handover_by_index'):
            d = deepcopy(self.prior)
            d[key] = '0'*64 if key.startswith('non') else ['1'*64]*2
            with self.assertRaisesRegex(ValueError,'Changed run bindings'):
                mp.base.rebuild(d)
            d['bindings_sha256'] = mp.sha([d['handover_by_index'],d['non_timing_ledger_sha256'],d['run']])
            with self.assertRaisesRegex(ValueError,'underlying trajectories'):
                mp.repeat_report(d,self.repeat,core=False)
