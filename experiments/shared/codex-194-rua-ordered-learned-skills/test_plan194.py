from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

import run194 as runner
from run194 import host, plan as p


def obs(k):
    return dict(frame=k,robot0_eef_pos=np.zeros(3),robot0_eef_quat=np.array([0.,0.,0.,1.]),
                robot0_gripper_qpos=np.zeros(2))


def sample(x,text):
    v = np.full((10,7),x['frame']/600,dtype=np.float32)
    v[:,3] = -0.
    v[:,6] = -.125 if text=='first' else .375
    return p.sha(p.encode([x['frame'],text])),v


class Ordered(unittest.TestCase):
    def test_ledger(self):
        doc,pin = p.locked()
        self.assertEqual(pin,'b04cd380875bca87d5c8704604db6c5b3d73b0225d82c2845e52c17d4e1c186d')
        self.assertEqual((doc['candidates'],doc['starts'],len(doc['cases'])),(330,8,11))
        self.assertEqual(Counter(row['panel'] for row in doc['cases']),{174:6,182:5})
        self.assertEqual(sorted(i for s in range(-1,4) for i in p.slots(s)),list(range(22)))
        for i in range(0,22,2):
            t,h,parts,tag = p.branch(i)
            u,m,other,ref = p.branch(i+1)
            self.assertEqual((t,h,parts),(u,m,other[::-1]))
            self.assertNotEqual(tag['key'],ref['key'])
            self.assertEqual({x['goal'] for x in parts},set(t.goal.split('-')))
            self.assertEqual(parts[0]['goal']==t.goal.split('-')[0],i%4==0)
        for i in [True,22,-1]:
            self.assertRaises(ValueError,p.branch,i)

    def test_no_duplicate_or_missing_pilot(self):
        with TemporaryDirectory() as td:
            root = Path(td)/'log'
            self.assertRaises(ValueError,runner.authorize,root,-1,'bypass')
            self.assertEqual(runner.authorize(root,-1,None)[1],[0,1])
            self.assertRaises(ValueError,runner.authorize,root,-1,None)
            self.assertRaises(FileNotFoundError,runner.authorize,root,0,None)

    def test_one_fresh_observation_per_block(self):
        seen,requested = [],[]
        def step(u):
            seen.append(u)
            return obs(len(seen))
        def predict(x,text):
            requested.append((x['frame'],text))
            return sample(x,text)
        texts = ['first','second']
        tape,wire = host.execute('dual goal',texts,obs(0),step,predict)
        self.assertEqual(requested,[(t,texts[t//280]) for t in range(0,560,10)])
        self.assertEqual((wire['returned'],wire['actionable'],wire['ticks']),(56,55,560))
        self.assertTrue(np.signbit(tape[:,3]).all())
        self.assertEqual(tape.tobytes(),np.stack(seen).tobytes())
        self.assertEqual(tape[279,6],-.125)
        self.assertEqual(tape[280,6],.375)
        self.assertEqual(tape[280,0],np.float32(280/600))
        for change in [dict(frame=270),dict(size=11),dict(prompt=wire['queries'][27]['prompt']),dict(applied='f'*64)]:
            altered = deepcopy(wire)
            altered['queries'][28].update(change)
            self.assertRaises(ValueError,host.verify,altered,texts)
        self.assertRaises(ValueError,host.verify,wire,texts[::-1])
        self.assertRaises(ValueError,host.verify,dict(wire,actionable=56),texts)

    def test_expiry_does_not_reset_or_send(self):
        stamp = [1]
        calls = []
        def step(u):
            calls.append(u)
            stamp[0] += 1
            return obs(len(calls))
        def predict(x,text):
            if text=='second':
                stamp[0] += host.WALL_NS
            return sample(x,text)
        self.assertRaises(ValueError,host.execute,'dual',['first','second'],obs(0),step,predict,clock=lambda:stamp[0])
        self.assertEqual(len(calls),280)

    def test_uncertain_write_aborts(self):
        seen = []
        def step(u):
            seen.append(u)
            raise OSError('no confirmation')
        self.assertRaises(OSError,host.execute,'dual',['first','second'],obs(0),step,sample)
        self.assertEqual(len(seen),1)
        for bad in [np.zeros((10,7)),np.zeros((12,7),np.float32),np.full((10,7),np.nan,np.float32)]:
            self.assertRaises(ValueError,host.execute,'dual',['first','second'],obs(0),step,lambda *_:('a'*64,bad))
        self.assertEqual(len(seen),1)
