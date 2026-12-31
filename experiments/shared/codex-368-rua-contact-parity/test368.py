"""Two real local script processes on synthetic black frames. No physical measurement."""
from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from read368 import N, ROLES, digest, gate, parity, clocks
from example368 import fixture, stub


class Parity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan, tape = fixture()
        cls.pin = digest(cls.plan)
        cls.direct, cls.d = stub(cls.plan,tape,'direct')
        cls.hybrid, cls.h = stub(cls.plan,tape,'hybrid')

    def check(self, hybrid):
        return parity.compare(self.plan,self.pin,self.direct,hybrid)

    def reject(self, change, passes_single=False):
        x = deepcopy(self.hybrid)
        change(x)
        if passes_single:
            gate.validate_trace(x['trace'])
        self.assertRaises(ValueError,self.check,x)

    def test_complete_black_stream(self):
        result = self.check(self.hybrid)
        self.assertTrue(result['input_parity'] and result['transport_parity'])
        self.assertFalse(result['score_eligible'])
        self.assertEqual(result['direct']['delegated_ticks'],0)
        self.assertEqual(result['hybrid']['delegated_ticks'],30)
        self.assertEqual(result['hybrid']['handbacks'],1)
        self.assertEqual(result['hybrid']['camera_hits'],N)
        self.assertNotIn('mujoco',sys.modules)

    def test_refuse_missing_or_shifted_control(self):
        self.assertRaises(ValueError,self.check,self.direct)
        self.reject(lambda x:x['delivery'][149].update(writer='brain'),True)
        self.reject(lambda x:x['delivery'][150].update(delegate=True),True)
        self.reject(lambda x:x['delivery'].pop(),True)
        self.reject(lambda x:x['delivery'][0].update(request_id='other'),True)

    def test_one_side_received_other_pixels(self):
        self.reject(lambda x:x['delivery'][0]['received'].update(brain=digest('bad')),True)

    def test_different_content_allowed_but_not_declared_matched(self):
        x = deepcopy(self.hybrid)
        altered = digest('other pixels')
        x['delivery'][9].update(packet=altered,received=dict.fromkeys(ROLES,altered))
        report = self.check(x)
        self.assertFalse(report['input_parity'])
        self.assertEqual(report['mismatched_indices'],[9])

    def test_signed_zero_and_action_swap(self):
        x = deepcopy(self.hybrid)
        t = x['trace']['ticks'][100]
        self.assertEqual(t['action'][2],0.)
        t['action'][2] = 0.
        gate.validate_trace(x['trace'])
        self.assertRaises(ValueError,self.check,x)
        self.reject(lambda x:x['delivery'][0]['proposed'].update(cerebellum=digest('other')),True)
        self.reject(lambda x:x['delivery'][0].update(applied=digest('other')),True)
        self.reject(lambda x:x['trace']['ticks'][1]['action'].pop())

    def test_terminal_time_cannot_pay_for_earlier_work(self):
        def shift(x):
            first,last = x['trace']['lifecycle']
            first['remaining_budget_after'] = last['remaining_budget_before'] = 120000
        self.reject(shift,True)
        clocks(self.h['ns'],self.h['wall'])
        rows = deepcopy(self.h['ns'])
        rows[1][2] = rows[1][1]+1
        self.assertRaises(ValueError,clocks,rows,self.h['wall'])

    def test_changed_identity(self):
        self.reject(lambda x:x.update(initial_state_sha256=digest('not reset')),True)
        self.reject(lambda x:x['trace']['external_policy'].update(policy_revision='different'),True)
        self.reject(lambda x:x['trace']['task'].update(seed_index=1),True)
        self.assertRaises(ValueError,parity.compare,self.plan,digest(1),self.direct,self.hybrid)

    def test_unresolved_cannot_count_as_a_pair(self):
        def unknown(x):
            x['trace']['ticks'][-1]['execution_status'] = 'unknown_execution'
            x['trace']['lifecycle'][-1]['operation'] = 'unknown_execution'
        self.reject(unknown,True)

    def test_apparently_valid_but_unequal_work(self):
        def additional(x):
            c = x['trace']['ticks'][80]['observation']['camera']
            c['cache_hits'] += 1
            c['read_requests'] += 1
            c['frame_ids'].append(c['frame_ids'][0])
        self.reject(additional, True)
        def repeated(x):
            for channel in (x['trace']['ticks'], x['delivery']):
                channel[15]['request_id'] = self.direct['delivery'][15]['request_id']
        self.reject(repeated, True)

    def test_schema_and_duplicate_fields(self):
        self.reject(lambda x:x['trace']['ticks'][0]['observation']['camera'].update(cache_hits=0))
        with TemporaryDirectory() as folder:
            p = Path(folder)/'dup.json'
            p.write_bytes(b'{"a":0,"a":1}')
            self.assertRaises(ValueError,parity.load,p)


if __name__ == '__main__':
    unittest.main()
