"""Offline conformance only. No recorded sensors, original weights, or MuJoCo."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import run341 as r
import single_example333 as example
from worker341 import Policy
from read341 import pin, oc, one, TEXT, q


class PhysicalPipes(unittest.TestCase):
    def test_time_grid(self):
        tick = r.source341.elapsed_tick
        for t in range(281):
            self.assertEqual(tick(1.5,1.5+t/20+1e-12),t)
        for bad in (1.,1.501,15.55,float('nan')):
            with self.assertRaises(ValueError):
                tick(1.5,bad)

    def test_plan(self):
        jobs = r.contract()['jobs']
        self.assertEqual(pin(jobs),'a717689e85b4b283e1e874a051c57fa505b8e15adfa920cc3f4df5760b5d686c')
        self.assertEqual([j['id'] for j in jobs],[t+a for t,order in [('140','ABCD'),('142','BCDA')] for a in order])
        with self.assertRaises(ValueError):
            r.audit.verify({},'0'*64)

    def test_worker_transmission(self):
        # A nonconstant synthetic image, swapped choice, measured motion against the upper route.
        frame = np.arange(256*256*3,dtype=np.uint8).reshape(256,256,3)
        brain = q.vision.Centers([(bytes(frame.size),False),(frame.tobytes(),True)]*3)
        models = {}
        for goal,sign in (('ap',-1),('ar',1)):
            demo = np.zeros((280,7),dtype=np.float32)
            demo[:,6] = -1
            demo[80:220,6] = 1
            demo[140:160,1] = .5*sign
            models[goal] = r.base.fit(demo)
        class Input(example.Display):
            def capture(self):
                a,b = super().capture()
                return a._replace(pixels=frame),b

            def proprio(self):
                out = super().proprio()
                out['robot0_eef_pos'][1] = -.02 if self.ticks>=150 else 0.
                return out

        with TemporaryDirectory() as tmp:
            path = Path(tmp).resolve()
            r.export(path,models,brain)
            upper,skill = (r.worker(path,k) for k in ('upper','skill'))
            with self.assertRaises(ValueError):
                Policy('upper',Path(skill[-2]),skill[-1])
            with self.assertRaises(ValueError):
                Policy('skill',Path(skill[-2]),'0'*64)
            reg = oc.plan(0,pin('synthetic341'),TEXT,pin('example A'),pin('example B'))
            episode = pin(['synthetic',341])
            tape,wire,record = one.execute_pipes(path,reg,'takeover',TEXT,episode,Input(episode),upper,skill)
            self.assertEqual(len(record['reads']),28)
            self.assertEqual(oc.audit_arm(reg,wire)['accepted_takeovers'],1)
            self.assertEqual(wire['rows'][15]['writer'],'direct')
            self.assertEqual(tape.shape,(280,7))
            dy = [0.]+[float(np.float32(-.02))]*6
            distances = brain.distances(frame.tobytes())
            r.proposals(wire['rows'],models,distances,dy)
            wire['rows'][15]['skill'][0] = '0'*64
            with self.assertRaises(ValueError):
                r.proposals(wire['rows'],models,distances,dy)
