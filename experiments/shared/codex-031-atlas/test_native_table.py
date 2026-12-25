import unittest
from copy import deepcopy
import json
import native_table as t


class Table(unittest.TestCase):
    def test_layer_and_roster(self):
        spec=t.locked()
        self.assertEqual(len(set(spec['keys'])),21)
        self.assertEqual(spec['horizon'],12)
        self.assertEqual(len({x['task'] for x in spec['plan']['items']}),4)
        self.assertEqual(len({x['handover'] for x in spec['plan']['items']}),5)
        self.assertNotEqual(t.camera()['cpu'],t.sim.lock()['cpu'])
        with self.assertRaises(ValueError):t.report([])
        old=json.loads((t.HERE/'policy_smoke.json').read_bytes())['rows']
        t.zero(old)
        with self.assertRaises(ValueError):t.clock(old[0]['online'],12)
        x=deepcopy(old[0]['online'])
        x['query_ticks']=list(range(1,281,12))
        x['clock']['full']['complete_calls']=24
        t.clock(x,12)
        self.assertEqual(x['query_ticks'][-1],277)
        old[1]['physical']['end']='f'*64
        with self.assertRaises(ValueError):t.zero(old)


if __name__=='__main__':unittest.main()
