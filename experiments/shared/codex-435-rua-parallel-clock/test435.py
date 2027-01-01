"""Only in-memory mutations of an already closed parallel-clock receipt."""
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]/'scripts'))
import vla_diag_rua_parallel_clock as test


class Parallel(unittest.TestCase):
    def setUp(self):
        self.doc = test.read(HERE/'parallel.json')
        self.assertEqual(test.digest(self.doc),'f540d5afd32740edf217d9fba7d25df5107a535e9aace23d2d3677a3a8b360ad')
        self.a, self.b, self.c = self.doc['instances']

    def rejects(self):
        with self.assertRaises(ValueError):
            test.verify(self.doc)

    def test_checked(self):
        result = test.verify(self.doc)
        self.assertTrue(result['passed'])
        self.assertIsNone(result['policy_score'])
        for part in result['instances']:
            self.assertEqual(part['returns'], sum(part['next_tick'].values()))
            self.assertEqual(280, part['skill'] + part['direct'] + part['holds'])

    def test_swapped_sensor(self):
        self.a['trace']['rows'][2]['wrist'] = self.b['trace']['rows'][2]['wrist']
        self.rejects()

    def test_foreign_ack(self):
        self.c['received']['skill'][0] = self.b['received']['skill'][0]
        self.rejects()

    def test_doubled_camera(self):
        self.a['captures'].append(0)
        self.rejects()

    def test_wrong_action_even_with_consistent_digests(self):
        r = self.a['trace']['rows'][0]
        r['applied'] = r['selected'] = self.c['trace']['rows'][0]['selected']
        self.rejects()

    def test_missing_handback(self):
        self.a['trace']['grants'].pop()
        self.rejects()

    def test_delayed_confirmation(self):
        self.b['trace']['confirmed_ns'][49] = 51*test.STEP
        self.rejects()

    def test_reference(self):
        self.a['replay_states'] = self.c['replay_states']
        self.rejects()

    def test_wait_attribution(self):
        self.c['trace']['rows'][0]['skill'] = self.c['trace']['rows'][0]['result']-1
        self.rejects()

    def test_staggered(self):
        self.c['origin_ns'] += 2_000_000_000
        self.assertFalse(test.verify(self.doc)['passed'])

    def test_too_few_commands(self):
        lane = dict(origin_ns=0, trace=dict(writes_ns=[0]*249,confirmed_ns=[14_000_000_000]*249))
        self.assertFalse(test.overlap([lane]*3)['passed'])

    def test_one_missing(self):
        self.doc['instances'][0] = dict(stage='render', origin_ns=0, error='0'*64)
        result = test.verify(self.doc)
        self.assertFalse(result['passed'])
        self.assertIsNone(result['overlap'])
        self.assertEqual(result['completed'],2)

    def test_lane_swap(self):
        self.doc['instances'].reverse()
        self.rejects()


if __name__=='__main__':
    unittest.main()
