import copy
import tempfile
import unittest
from pathlib import Path

import numpy as np

import audit_fixed as a
from replay_fixed import motion, goal_receivers


class Audit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan, cls.traces, cls.invalid = a.audit()

    def test_all_raw_controls_bound_and_denominator_conserved(self):
        self.assertEqual(len(self.traces), 84)
        self.assertEqual(sum(r['steps'] for t, r in self.traces.values()), 27720)
        self.assertEqual(len(self.invalid), 10)
        self.assertEqual(sum('language_no_op' in v for v in self.invalid.values()), 3)
        self.assertEqual(sum('split_runtime_block' in v for v in self.invalid.values()), 7)

    def test_receipt_state_and_clocks_not_optional(self):
        trace, rc = self.traces['libero_object-00-i13-clean']
        frames = trace['frames']
        for bad in (frames[:-1], [dict(frames[0], wait_ns=0)] + frames[1:],
                    [dict(frames[0], query=False)] + frames[1:], [dict(frames[0], sim_s=1)] + frames[1:]):
            with self.assertRaises(ValueError):
                a.verify_frames(bad, len(frames))
        _, entries = a.load()
        row = trace['row']
        runtime = a.read_index(a.EVIDENCE, self.plan)['runtime_by_original_digest'][trace['runtime_sha256']]
        for key in ['states_sha256', 'terminal_state_sha256', 'trace_sha256', 'checker_sha256']:
            with self.assertRaises(ValueError):
                a.verify_trial(row, entries[row['variant_id']], trace, dict(rc, **{key:'0'*64}),
                               runtime, a.digest(self.plan))

    def test_unknown_or_edited_archive_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/'trace').write_bytes(b'bad')
            with self.assertRaises(ValueError):
                a.read_file(root, {'sha256':{'trace':'f'*64}}, 'trace')
            (root/'index.json').write_bytes((a.EVIDENCE/'index.json').read_bytes())
            with self.assertRaises(ValueError):
                a.read_index(root, self.plan)

    def test_pair_gate_uses_inputs_not_success(self):
        block = {t['row']['condition']:t for t, _ in self.traces.values() if t['row']['pair'] == 'libero_goal-01-i05'}
        self.assertFalse(any(a.pair_reasons(block).values()))
        for key in ['rng_before', 'rng_after', 'init_sha256', 'initial_state_sha256']:
            changed = dict(block, action_delay=dict(block['action_delay'], **{key:None}))
            with self.assertRaises(ValueError):
                a.pair_reasons(changed)
        failed = copy.deepcopy(block)
        failed['action_delay']['frames'][0]['state_sha256'] = failed['clean']['frames'][0]['state_sha256']
        self.assertIn('no_first_step_actuator_effect', a.pair_reasons(failed)['action_delay'])
        self.assertNotEqual(block['clean']['initial_state_sha256'], block['object_dynamics']['initial_state_sha256'])

    def test_receiver_uses_declared_region_owner_and_motion_maxima(self):
        region = 'main_table_stove_front_region'
        problem = {'regions':{region:{'target':'main_table'}}, 'fixtures':{'table':['main_table']}}
        self.assertEqual(goal_receivers(problem, {'plate_1'}, [['on','plate_1',region]]), ['main_table'])
        with self.assertRaises(ValueError):
            goal_receivers(problem, {'plate_1'}, [['on','plate_1','main_table_unknown']])
        delta, angle = motion(np.array([[[0,0,0]], [[0,0,.03]], [[0,0,0]]]),
                              np.array([[[1,0,0,0]], [[0,1,0,0]], [[-1,0,0,0]]]))
        self.assertAlmostEqual(delta[0], .03)
        self.assertAlmostEqual(angle[0], 180)
