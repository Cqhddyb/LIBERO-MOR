from copy import deepcopy
import unittest
import numpy as np

import run145 as r


def mock(i):
    _,pair,actions,_,key = r.trial(i)
    rest = {name:0. for j,name in enumerate((*r.art.LEVELS,'knob')) if j not in map(r.art.axis,actions)}
    evidence = dict(truth='0'*r.N,contact='0'*r.N,unrequested=rest,max_mm=0.,max_deg=0.)
    physical = dict(key=key,states='1'*64,joints='2'*64,prefix='3'*64,commands='4'*64,events=evidence,
                    score=r.metrics.score(pair,actions,evidence,horizon=r.N))
    online = dict(first_input=r.sha(str(i).encode()),without_text='0'*64,query_ticks=r.STEPS.copy(),
                  clock=dict(wall_ns=100,request_ns=[1]*47,sim_s=28.))
    return dict(slot=i,gate=r.GATE,profile=r.PROFILE,physical=physical,online=online,
                replay=r.sha(r.encode(physical)),exclusive=True)


class Dispatch(unittest.TestCase):
    def test_new_identity(self):
        self.assertEqual(r.sha(r.encode(r.locked())),'dff3cfab2774db7893f2c138a7c119a567e8a7fb3093cb725bc10f6ddd06e524')
        self.assertEqual(len({r.trial(i)[-1] for i in range(48)}),48)
        for i in (-1,48,False):
            self.assertRaises(ValueError,r.trial,i)

    def test_same_non_language_packet(self):
        for k in range(12):
            rows = [mock(i) for i in range(4*k,4*k+4)]
            self.assertEqual(r.quartet(k,rows),r.sha(r.encode(rows)))
            self.assertRaises(ValueError,r.quartet,k,rows[::-1])
            rows[3]['online']['without_text'] = '9'*64
            self.assertRaises(ValueError,r.quartet,k,rows)

    def test_observation_by_inclusion(self):
        gate = r.base.gate
        raw = gate.inputs('base')
        data = dict(raw,qpos='private',true_goal='hidden',metadata='not a policy input')
        spec = gate.contract(gate.adapter.INTERFACE)
        send = r.packet(data,spec,'turn on the stove')
        self.assertEqual(set(send),set(raw))
        self.assertEqual(send['instruction'],'turn on the stove')
        self.assertTrue(gate.packet(send,spec).endswith(raw['robot0_eye_in_hand_image'].tobytes()))
        self.assertRaises(ValueError,r.packet,data,dict(spec,uses_language=False),'x')

    def test_reject_stale_or_fake(self):
        row = mock(0)
        for bad in [dict(row,gate='0'*64),dict(row,profile='0'*64),dict(row,replay='0'*64)]:
            self.assertRaises(ValueError,r.verify,0,bad)
        row['physical']['score']['task']['terminal'] = True
        row['replay'] = r.sha(r.encode(row['physical']))
        self.assertRaises(ValueError,r.verify,0,row)

    def test_clock_charged_once(self):
        c = dict(wall_ns=list(range(0,(r.N+1)*10,10)),sim_s=np.arange(0,r.N+1).astype(float).tolist(),
                 requests_ns=[[10*k-9,10*k-1] for k in r.STEPS])
        c['sim_s'] = [v/20 for v in c['sim_s']]
        c['blocked_ns'] = deepcopy(c['requests_ns'])
        self.assertEqual(r.compact_clock(c),dict(wall_ns=5600,sim_s=28.,request_ns=[8]*47))
        c['blocked_ns'].pop()
        self.assertRaises(ValueError,r.compact_clock,c)
        row = mock(0)
        row['online']['clock']['wall_ns'] = 47
        self.assertRaises(ValueError,r.verify,0,row)


if __name__=='__main__':
    unittest.main()
