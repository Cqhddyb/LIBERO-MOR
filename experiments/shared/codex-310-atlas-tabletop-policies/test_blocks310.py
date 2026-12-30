"""Offline chain tests. In-memory fixtures are not observations or releases."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import blocks310 as b


def fixtures():
    def fixture(m,i):
        ref = b.locked()['rows'][i]
        _,_,a,z = ref['scene'].split('--')
        other = 'white_yellow_mug_1'
        names = (a+'_1',z+'_1','wooden_tray_1','basket_1',other)
        empty = '0'*560
        item = dict(max_mm=0,max_deg=0,contact_ticks=0,within_limits=True)
        streams = dict(fingers=dict.fromkeys(names,empty),atoms=dict.fromkeys(('ap','ar','bp','br'),empty),
                       collateral=dict(by_body={other:item},minimal_effect=True,contact_ticks=0))
        stub = b.pin('synthetic')
        physical = dict(commands=stub,states=stub,end=stub,streams=streams,close_segments=[])
        steps = list(range(1,561,b.BLOCKS[m]))
        packet = b.pin(['fixture-only',i])
        clock = dict(ticks=560,sim_s=28,wall_s=56,wall_minus_sim_s=28,sim_per_wall=0.5,blocked_s=1,
                     request_union_s=1,request_sum_s=1,complete_calls=len(steps),inflight_calls=0,
                     nonblocking_inflight_s=0,p50_ms=10,p95_ms=30)
        return dict(ticket=b.audit.tag(m,i),hardware=b.DEVICE,exclusive_at_end=True,
                    physical=physical,replay=b.pin(physical),inputs=[packet]+[stub]*(len(steps)-1),
                    online=dict(query_ticks=steps,worker_ms_p50_p95=[10.,30.],clock=dict(full=clock,first_strict=None)),
                    initial=dict(reset=ref['expected'],before=packet,after=packet),
                    chunks=dict(used=[min(b.BLOCKS[m],561-t) for t in steps],native=stub,submitted=stub))
    return [{m:[fixture(m,i) for i in b.indices(n)] for m in b.BLOCKS} for n in range(4)]


class Blocks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = {name:b.read(b.HERE/(name+'.json.gz')) for name in b.PILOT}
        cls.batches = fixtures()
        cls.pins = [b.pin(rows) for rows in cls.batches]

    def test_membership(self):
        keys = {b.audit.tag(m,i)['key'] for m in b.BLOCKS for i in range(8)}
        for k in range(4):
            ids = b.indices(k)
            self.assertEqual((ids.start%2,len(ids)),(0,80))
            for m in b.BLOCKS:
                keys.update(b.audit.tag(m,i)['key'] for i in ids)
        self.assertEqual(len(keys),656)
        for bad in (True,0.0,-1,4):
            self.assertRaises(ValueError,b.indices,bad)

    def test_prior_pin_and_policy_binding(self):
        grant = b.assignment('tbd',1,self.pins[:1])
        self.assertNotEqual(grant['previous'],b.assignment('tbd',1,self.pins[1:2])['previous'])
        self.assertNotEqual(grant['tickets_sha256'],b.assignment('molmo',1,self.pins[:1])['tickets_sha256'])
        self.assertRaises(ValueError,b.assignment,'tbd',1,[])
        self.assertRaises(ValueError,b.assignment,'tbd',2,[self.pins[0]]*2)
        self.assertRaises(ValueError,b.assignment,'tbd',1,[b.PILOT['first']])

    def test_reject_missing_or_inconsistent(self):
        batch = deepcopy(self.batches[0])
        batch['molmo'][0]['inputs'][0] = '3'*64
        batch['molmo'][0]['initial'].update(before='3'*64,after='3'*64)
        self.assertRaisesRegex(ValueError,'across policies',b.paired,0,batch,[])
        batch['tbd'].pop()
        self.assertRaisesRegex(ValueError,'incomplete batch',b.paired,0,batch,[])
        self.assertRaises(ValueError,b.paired,1,self.batches[0],self.pins[:1])
        self.assertRaises(ValueError,b.validate,self.data,self.batches[:1],self.pins[-1:])

    def test_no_scoring_partial_chain(self):
        result = b.validate(self.data,self.batches[:1],self.pins[:1])
        self.assertIsNone(result['score'])
        self.assertEqual(result['positions_per_policy'],88)
        self.assertEqual(result['blocks'][0]['calls'],{'tbd':3760,'molmo':4480})
        self.assertRaisesRegex(ValueError,'partial panel',b.assemble,self.data,self.batches[:3],self.pins[:3])

    def test_duplicate_packet_across_blocks(self):
        rows = deepcopy(self.batches[1])
        first = self.batches[0]['molmo'][0]['inputs'][0]
        for v in rows.values():
            v[0]['inputs'][0] = first
            v[0]['initial'].update(before=first,after=first)
        self.assertRaisesRegex(ValueError,'between blocks',b.validate,self.data,[self.batches[0],rows],
                               [self.pins[0],b.pin(rows)])

    def test_original_full_panel_order(self):
        panel = b.assemble(self.data,self.batches,self.pins)
        self.assertEqual(set(panel),set(b.locked()['parts']))
        for rows in panel['remaining'].values():
            self.assertEqual([r['ticket']['index'] for r in rows],list(range(8,328)))


if __name__=='__main__':
    unittest.main()
