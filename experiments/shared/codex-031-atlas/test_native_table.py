import unittest
from copy import deepcopy
import json
import native_table as t


class Table(unittest.TestCase):
    def test_revision_needs_external_commitment(self):
        spec=t.locked()
        data=dict(identity=spec['identity'].copy(),rows=[],plan_sha256=spec['plan_sha256'])
        def compute(**kw):return t.breadth.score(spec['plan'],spec['plan_sha256'],data,**kw)
        with self.assertRaises(ValueError):compute()
        self.assertFalse(compute(revision_identity_sha256=t.IDENTITY)['complete'])
        for k,v in [('policy','f'*40),('adapter','a'*64),('reset_seed',4)]:
            data['identity']=dict(spec['identity'],**{k:v})
            with self.assertRaises(ValueError):compute(revision_identity_sha256=t.IDENTITY)
        with self.assertRaises(ValueError):t.recover(b'0'*53851)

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
