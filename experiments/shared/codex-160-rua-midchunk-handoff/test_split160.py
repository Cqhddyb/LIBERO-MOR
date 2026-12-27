import unittest

import numpy as np

import run160 as t
from run160 import audit as a


class Split(unittest.TestCase):
    def test_boundaries(self):
        for path in a.PATHS:
            route = a.split(a.SOURCE,560,280,path)
            self.assertEqual(len(route),48)
            self.assertEqual([(r.query,r.start,r.offset,r.count) for r in route[23:25]],
                             [(23,276,0,4),(23,280,4,8)])
            self.assertEqual(route[-1].count,8)
            self.assertEqual([r.start+i for r in route for i in range(r.count)],list(range(560)))
            self.assertEqual(len({r.writer for r in route}),len(set(path)))

    def test_every_cut(self):
        for cut in range(1,60):
            spans = a.split(range(1,61,12),60,cut,'SD')
            self.assertEqual(sum(s.count for s in spans if s.writer=='skill'),cut)
            self.assertEqual(len(spans),5+int(cut%12!=0))
            self.assertEqual([s.query*12+s.offset+i for s in spans for i in range(s.count)],list(range(60)))

    def test_invalid(self):
        for seq in ([],[True],[1,13,13],[1,13,26,25],[0,1],[1,22],[1,4,25],[1,2,31],['1']):
            self.assertRaises(ValueError,a.split,seq,30,10,'SD')
        for n in (-1,0,True,30,31):
            self.assertRaises(ValueError,a.split,[1,13],30,n,'DD')
        self.assertRaises(ValueError,a.split,[1,13],30,5,'SSS')

    def test_enforced_writer_and_backend(self):
        src = np.linspace(-1,1,3920,dtype=np.float32).reshape(560,7)
        src[279,-1] = -0.
        for path,n in zip(a.PATHS,(0,24,24,48),strict=True):
            seen = []
            def tick(u):
                seen.append(u.copy())
                return a.dummy()
            r = a.replay(src,path,initial=a.dummy(),step=tick)
            self.assertEqual(np.stack(seen).tobytes(),src.tobytes())
            self.assertEqual((r['tickets'],r['returned'],r['stale_rejected']),(48,n,True))
            self.assertEqual(r['split_tail'],a.action_hash(src[280:288]))
        self.assertRaises(ValueError,a.replay,src.astype(np.float64),'DS')
        self.assertRaises(ValueError,a.replay,src,'DS',step=tick)

    def test_no_replay_on_lost_ack(self):
        called = []
        def uncertain(u):
            called.append(1)
            if len(called)==281:
                raise RuntimeError('unknown execution')
            return a.dummy()
        with self.assertRaises(RuntimeError):
            a.replay(np.zeros((560,7),np.float32),'SD',initial=a.dummy(),step=uncertain)
        self.assertEqual(len(called),281)

    def test_no_repeat(self):
        parts = t.jobs(True)+t.jobs(False)
        self.assertEqual(len({p['key'] for p in parts}),744)
        self.assertEqual(len({p['slot'] for p in parts}),178)
        self.assertEqual({p['slot'] for p in parts if p['layer']=='physics'}, {0,1,2,3,4,5,110,111})
        self.assertRaises(ValueError,t.check,[],True)
