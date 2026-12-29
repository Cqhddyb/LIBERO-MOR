"""No device, model, rendered scene, or new physical request."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import run254 as r
from run254 import age, pin, sha
from test_age254 import Fake, view


class Controls(unittest.TestCase):
    def test_grant_and_no_reuse(self):
        self.assertEqual(r.PROFILES['tbd'],r.panel.base.source.tbd.locked()[0]['profile'])
        self.assertEqual(r.PROFILES['molmo'],r.panel.base.source.molmo.locked()[0]['starts'][0]['profiles']['ap'])
        with tempfile.TemporaryDirectory() as tmp,patch.object(r,'HERE',Path(tmp)):
            root = r.HERE/'episodes'
            expected = pin(r.permit())
            self.assertEqual(expected,'7c6cf0db4d9f9c85c8fa6412325cc03edd5623e679ff767acad31cc4c702f93b')
            with self.assertRaises((ValueError,RuntimeError)):
                r.authorize(root,'tbd',expected)
            r.save(r.HERE/'grant-pilot.json',r.permit())
            self.assertEqual(r.authorize(root,'tbd',expected),[0,1,2])
            self.assertEqual(r.authorize(root,'molmo',expected),[3,4,5])
            (root/'tbd').mkdir(parents=True)
            with self.assertRaises((ValueError,RuntimeError)):
                r.authorize(root,'tbd',expected)
            r.save(r.HERE/'pilot.json',{})
            with self.assertRaises((ValueError,RuntimeError)):
                r.authorize(root,'molmo',expected)

    def test_every_submitted_byte(self):
        for h in (10,12):
            tape = np.zeros((280,7),np.float32)
            blocks = np.zeros(((280+h-1)//h,h,7),np.float32)
            states = ['c'*64]*280
            ref = dict(states=pin(states[:120]),prefix=sha(tape[:120].tobytes()))
            rec = r.evidence(tape,blocks,states,ref,h)
            self.assertEqual(rec['block'],sha(blocks[120//h].tobytes()))
            tape[119,1] = -0.
            with self.assertRaises((ValueError,RuntimeError)):
                r.evidence(tape,blocks,states,ref,h)
            blocks.reshape(-1,7)[119,1] = -0.
            with self.assertRaises((ValueError,RuntimeError)):
                r.evidence(tape,blocks,states,ref,h)
            tape[119,1] = blocks.reshape(-1,7)[119,1] = 0.
            states[119] = 'e'*64
            with self.assertRaises((ValueError,RuntimeError)):
                r.evidence(tape,blocks,states,ref,h)

    def test_dynamic_delivery_against_true_prior(self):
        def synth(i):
            trial,_,ref,tag = r.branch(i)
            name = tag['source']
            h = r.HORIZONS[name]
            a,b = view(),view()
            for x in [a,b]:
                x[age.TEXT] = trial.prompt
            b[age.POS][:] = 0.5
            b[age.CAM][:] = 13
            b[age.WRIST][:] = 21
            _,data = age.apply(a,b,tag['mode'],Fake(h).spec)
            packets = ['d'*64]*len(range(1,281,h))
            packets[60//h],packets[120//h] = data['old_packet'],data['sent_packet']
            phys = dict(endpoint=dict(language=None,predicates={trial.goal:False}),actuation=None,
                        commands_sha256='f'*64,process={'terminal':dict(goal_maintained=False,strict_first=None)})
            tc = dict(states=ref['states'],prefix=ref['prefix'],block='a'*64,later='b'*64,after='c'*64,native='d'*64)
            ticks = list(range(1,281,h))
            spans = [(10000*i-9000,10000*i-6000) for i in ticks]
            cost = r.clock_report(dict(wall_ns=[i*10000 for i in range(281)],sim_s=[i/20 for i in range(281)],
                                       requests_ns=spans,blocked_ns=spans),280,None)
            return dict(ticket=tag,device=r.DEVICE,profile=r.PROFILES[name],exclusive=True,packets=packets,
                        inputs=data,transport=tc,online=dict(query_ticks=ticks,worker_ms_p50_p95=[.001,.002],clock=cost),physical=phys,
                        replay=pin(phys))
        rows = {k:[synth(i) for i in r.slots(k)] for k in r.HORIZONS}
        self.assertIsNone(r.pair(rows)['score'])
        rows['tbd'][0]['packets'][2] = 'a'*64
        with self.assertRaises((ValueError,RuntimeError)):
            r.pair(rows)
        rows['tbd'][0]['packets'][2] = 'd'*64
        clock = rows['molmo'][0]['online']['clock']['full']
        clock['blocked_s'] = 0.
        with self.assertRaises((ValueError,RuntimeError)):
            r.pair(rows)
        clock['blocked_s'] = clock['request_sum_s']
        rows['molmo'][0]['exclusive'] = False
        with self.assertRaises((ValueError,RuntimeError)):
            r.pair(rows)

    def test_clock_original_intervals_only(self):
        queries = list(range(1,281,12))
        clock = dict(wall_ns=[i*10**8 for i in range(281)],sim_s=[i/20 for i in range(281)],
                     requests_ns=[(int((i-1)*1e8),int((i-1)*1e8+1e6)) for i in queries])
        clock['blocked_ns'] = list(clock['requests_ns'])
        online = dict(worker_ms=[.9]*len(queries),query_ticks=queries,changed_frames=[],changed_queries=[],
                      clock=r.clock_report(clock,280,None))
        self.assertEqual(r.clock(clock,online,12,None)['clock']['full']['complete_calls'],24)
        clock['blocked_ns'].pop()
        with self.assertRaises((ValueError,RuntimeError)):
            r.clock(clock,online,12,None)


if __name__=='__main__':
    unittest.main()
