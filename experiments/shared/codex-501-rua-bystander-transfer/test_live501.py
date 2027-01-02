"""Offline protocol tests only: synthetic labels, RGB and actuator queue, no published test views."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import physical501 as ph
from physical501 import bank as b, fit as f


class TestLive(unittest.TestCase):
    def test_cold(self):
        r = f.learner
        frames = [bytes([v])*r.SIZE for v in (255,1)]
        model = r.fit([['a','b',1],['a','b',-1]],frames)
        text = (r.PREFIX+'b'+r.SUFFIX).encode()
        a,elapsed = ph.route(model,text,frames[0])
        self.assertEqual(a,dict(side=-1,margin=-254**2*r.SIZE))
        self.assertTrue(all(v>0 for v in elapsed.values()))

    def test_handoff(self):
        import numpy as np
        from vla_diag_rua_hybrid import Hybrid,INPUTS
        obs = dict(zip(INPUTS[2:],[[0.,0.,1.],[0.,0.,0.,1.],[0.,0.]],strict=True))
        steps = []
        def step(cmd):
            steps.append(cmd.copy())
            return obs
        host = Hybrid('sample',obs,step)
        seq = np.zeros((280,7),dtype=np.float32)
        seq[:,0] = np.linspace(-1,1,280,dtype=np.float32)
        events,acks = ph.handoff(host,iter(seq),lambda t: self.assertEqual(len(steps),t))
        self.assertEqual(events,b.EVENTS)
        self.assertEqual(np.array(steps).tobytes(),seq.tobytes())
        self.assertEqual(acks,b.digest([dict(start=t,end=t+1,remaining=279-t,writer='skill') for t in range(280)]))
        self.assertEqual(host.owner,'closed')
        with self.assertRaises(ValueError):
            host.submit([seq[0].tolist()],frame=280)

    def test_fallback_and_reversal(self):
        m = [[100,1],[1,81]]
        words = [['red',None,-1],['red',None,1]]
        self.assertEqual(f.score(words,m,m[0],'blue'),f.score(words,m,m[0],'green'))
        b = [['red','blue',-1],['red','blue',1]]
        self.assertEqual(f.score(b,m,m[0],'blue')['side'],1)

    def test_repeated_or_missing(self):
        with self.assertRaises(ValueError):
            b.tally([dict(index=0,request='a')]*2)
        with self.assertRaises(ValueError):
            b.card([dict(index=0,request='a',arm='B')])

    def test_binding(self):
        p,data = b.design()
        self.assertEqual(len(b.jobs(p,'pilot')),16)
        self.assertEqual(len(b.jobs(p,'rest')),48)
        for j in p['jobs']:
            word = b.task.generate(j['index'],2*j['slot'])[0]['semantic'][1].replace('_',' ')
            labels = data[0]['actors'][j['model']]['labels']
            self.assertNotIn(word,[q[0] for q in labels])
            self.assertEqual([q[1] for q in labels].count(word),16 if j['model'][1]=='B' else 0)

    def test_gram(self):
        import numpy as np
        arr = np.random.default_rng(5).integers(0,256,(32,f.learner.SIZE),dtype=np.uint8)
        vec = arr[2].astype(np.int64)
        self.assertEqual(ph.products(arr.tobytes(),arr[2].tobytes()),[int((vec*x).sum()) for x in arr])


if __name__=='__main__':
    unittest.main()
