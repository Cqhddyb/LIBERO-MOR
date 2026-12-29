"""Synthetic command, permission and assignment tests. No motion issued to a simulator."""
import json
import gzip
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import run280 as r
from run280 import early,grace


class TestGrace(unittest.TestCase):
    def setUp(self):
        self.tape = np.linspace(-.9,.83,280*7,dtype='<f4').reshape(280,7)
        self.tape[:,6] = 0
        self.tape[:6,6] = [1,1,1,-1,-1,-1]
        self.obs = dict(robot0_eef_pos=np.zeros(3),robot0_eef_quat=np.array([0.,0.,0.,1.]),
                        robot0_gripper_qpos=np.zeros(2))
        self.sent = []

    def step(self,x):
        self.sent.append(x.copy())
        return self.obs

    def test_reclosing_does_not_restart_timer(self):
        self.tape[6:26,6] = .35123
        log = grace.drive('unit',self.obs,self.step,self.tape)
        self.assertEqual(grace.boundary(self.tape),(6,26))
        self.assertEqual(log,r.control(26))
        self.assertEqual(log['event']['remaining'],254)
        sent = np.stack(self.sent)
        self.assertEqual(sent[:26].tobytes(),self.tape[:26].tobytes())
        self.assertEqual(sent[26:,6].tobytes(),self.tape[25,6].tobytes()*254)
        self.assertEqual(sent[26:,:6].tobytes(),bytes(254*6*4))

    def test_at_horizon_and_no_time(self):
        for end in (None,259,260,261,280):
            self.tape[:,6] = 0
            if end:
                self.tape[end-6:end,6] = [1,1,1,-1,-1,-1]
            expected = None if end is None or end>260 else end+20
            self.assertEqual(grace.boundary(self.tape),(end,expected))
            if not expected or expected==280:
                self.assertEqual(self.tape.tobytes(),early.hold(self.tape,expected).tobytes())

    def test_negative_zero_gripper(self):
        self.tape[25,6] = -0.
        grace.drive('unit',self.obs,self.step,self.tape)
        self.assertEqual(np.stack(self.sent)[26:,6].tobytes(),np.float32(-0.).tobytes()*254)

    def test_no_double_or_skipped_ack(self):
        gate = grace.Grace()
        for k,x in enumerate(self.tape[:26],1):
            self.assertEqual(gate.acknowledge(k,float(x[6])),k==26)
            for n in (k,k+2):
                with self.assertRaises(ValueError):
                    gate.acknowledge(n,1.)
        with self.assertRaises(ValueError):
            gate.acknowledge(27,0.)

    def test_no_retry_on_failed_step(self):
        def stop(cmd):
            if len(self.sent)==10:
                raise TimeoutError('unconfirmed step')
            return self.step(cmd)
        with self.assertRaises(TimeoutError):
            grace.drive('unit',self.obs,stop,self.tape)
        self.assertEqual(len(self.sent),10)

    def test_registration(self):
        jobs,base = r.registry()
        self.assertEqual([(j['row'],j['trigger']) for j in jobs[:2]],[(0,84),(1,133)])
        self.assertEqual((len(jobs),len(base)),(102,126))
        self.assertEqual(r.order('pilot',None)['ids']+r.order('rest','b'*64)['ids'],list(range(102)))
        self.assertTrue(all(j['trigger']==20+j['opening']<280 for j in jobs))
        with self.assertRaises(ValueError):
            r.order('rest',None)
        with patch.object(grace,'DELAY',21):
            doc = json.loads(gzip.decompress((r.HERE/'plan.json.gz').read_bytes()))
            with self.assertRaises(ValueError):
                r.plan.build([{k:j[k] for k in r.plan.FIELDS} for j in doc['paths']])


if __name__=='__main__':
    unittest.main()
