from collections import Counter
import unittest

import numpy as np

import run147 as r
from vla_diag_rua_hybrid import INPUTS


class Final(unittest.TestCase):
    def setUp(self):
        self.clock = 0
        self.calls = 0
        self.delay = 0
        self.obs = dict(zip(INPUTS[2:],(np.zeros(3),np.array([0.,0.,0.,1.]),np.zeros(2))))
        def capture(cam):
            self.calls += 1
            self.clock += self.delay
            return np.full((256,256,3),self.calls,np.uint8)
        self.frames = r.Frames(capture,r.publish,version=r.VERSION,permissions={'public':r.sensor.CAMERAS})
        def step(command):
            self.clock += 1
            return self.obs
        self.host = r.CommandWindow('test',self.obs,step,budget=2,wall_ns=10,clock=lambda:self.clock,frames=self.frames)
        self.actions = [[0.]*7]*2

    def close(self):
        h = self.host
        return h.submit(h.issue('skill',2,frame=0),self.actions)

    def read(self,frame=2,profile='public'):
        return self.host.read_final(r.sensor.CAMERAS[0],frame=frame,profile=profile)

    def test_read_only(self):
        self.assertRaises(ValueError,self.read,0)
        self.assertEqual(self.close()['acknowledged'],2)
        self.assertRaises(ValueError,self.read,1)
        self.assertRaises(ValueError,self.read,2,'private')
        self.assertRaises(ValueError,self.host.read,r.sensor.CAMERAS[0],frame=2,profile='public')
        self.read().fill(0)
        self.assertTrue(np.all(self.read()==1))
        self.assertEqual((self.calls,self.host.tick),(1,2))
        self.assertRaises(ValueError,self.host.issue,'direct',1,frame=2)
        self.assertTrue(self.host.grants[0]['returned'])
        self.assertFalse(self.host.availability()['can_issue'])

    def test_expired_before_final(self):
        self.clock = 8
        a = self.close()
        self.assertTrue(a['wall_reached'])
        self.assertEqual(a['executed'],2)
        self.assertRaises(r.WallDeadline,self.read)
        self.assertEqual(self.calls,0)

    def test_expired_in_capture(self):
        self.close()
        self.delay = 8
        self.assertRaises(r.WallDeadline,self.read)
        self.assertRaises(r.WallDeadline,self.read)
        self.assertEqual(self.calls,1)
        self.assertEqual(self.host.tick,2)

    def test_clock_fault_cannot_be_repaired_by_another_read(self):
        self.close()
        self.clock = 1
        self.assertRaises(ValueError,self.read)
        self.clock = 3
        self.assertRaises(ValueError,self.read)
        self.assertEqual(self.calls,0)

    def test_early_close(self):
        self.clock = 9
        self.assertEqual(self.close()['executed'],1)
        self.assertRaises(ValueError,self.read,1)
        self.assertEqual(self.calls,0)

    def test_cache_never_crosses_a_tick(self):
        cam = r.sensor.CAMERAS[0]
        self.host.read(cam,frame=0,profile='public')
        self.close()
        self.assertTrue(np.all(self.read()==2))
        self.assertEqual(self.frames.hits,0)

    def test_unknown_backend_is_not_timeout(self):
        self.host._host._step = lambda command: (_ for _ in ()).throw(RuntimeError('simulator failed'))
        self.assertRaises(RuntimeError,self.close)
        self.assertRaises(ValueError,self.read,0)
        self.assertEqual(self.calls,0)


class Design(unittest.TestCase):
    def test_screen(self):
        jobs,_ = r.bank.reference()
        indices = [r.roster(g)['branch'] for g in range(20)]
        self.assertEqual(len(set(indices)),20)
        for l in range(5):
            rows = [jobs[i] for i in indices[4*l:4*l+4]]
            self.assertEqual(len({j['route'] for j in rows}),4)
            self.assertEqual(len({(j['fault'],j['suffix']) for j in rows}),4)
            self.assertEqual({j['init'] for j in rows},{l})
        self.assertEqual(Counter(r.roster(g)['order'][0] for g in range(4,20)),dict(repeat=8,cache=8))
        self.assertRaises(ValueError,r.roster,20)
        self.assertRaises(ValueError,r.roster,False)

    def test_reads(self):
        self.assertEqual([r.capture_counts(i,'cache') for i in range(10)],[0,1,2,2,2,2,2,3,4,4])
        self.assertEqual(r.capture_counts(174,'cache'),58)
        self.assertEqual(r.capture_counts(174,'repeat'),174)
        rgb = np.full((256,256,3),4,np.uint8)
        for cam in r.sensor.CAMERAS:
            for tick in (130,140,150):
                out = r.publish(tick,cam,'public',rgb)
                self.assertEqual(r.sha(out.tobytes())==r.BLACK,tick==140 and cam==r.sensor.CAMERAS[0])


if __name__=='__main__':
    unittest.main()
