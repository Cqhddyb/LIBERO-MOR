"""Conformance tests with synthetic bytes. No model calls or physical samples."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]/'scripts'),str(HERE.parent/'codex-296-rua-explicit-recovery')]
from vla_diag_rua_return_camera import Boundary,Commitment,ReturnCamera
from example296 import h,Fixture


class Camera(unittest.TestCase):
    def setUp(self):
        self.key = Boundary(h.pin('one'),h.pin('grant'),280,h.pin('estado'),h.pin('action'),
                            'supervisor',h.pin('visible'))
        self.frames = (bytes([9])*h.SIZE,bytes([17])*h.SIZE)
        self.c = Commitment(self.key,tuple(map(h.sha,self.frames)))
        self.host = ReturnCamera(2)
        self.reads = 0

    def supply(self):
        self.reads += 1
        return self.key,self.frames

    def get(self):
        return self.host.read(self.c,lambda:self.key,self.supply)

    def test_parallel(self):
        with ThreadPoolExecutor(max_workers=6) as pool:
            values = list(pool.map(lambda _:self.get(), range(18)))
        self.assertEqual((self.reads,sum(h for _,h in values)),(1,17))
        self.assertTrue(all(f==self.frames for f,_ in values))

    def test_boundary_even_with_equal_pixels(self):
        self.get()
        for name in ('session','previous_grant','state','applied_chain','publication_profile','tick','role'):
            new = replace(self.key,**{name:{'tick':279,'role':'skill'}.get(name,h.pin('other'))})
            self.assertRaises(ValueError,self.host.read,self.c,lambda:new,self.supply)
            # A stale producer must not fill a valid new key even with byte-identical images.
            c = replace(self.c,origin=new)
            self.assertRaises(ValueError,self.host.read,c,lambda:new,self.supply)
            self.assertFalse(self.host.read(c,lambda:new,lambda:(new,self.frames))[1])

    def test_recheck_committed_bytes_on_hits(self):
        self.get()
        other = replace(self.c,ordered_rgb=self.c.ordered_rgb[::-1])
        self.assertRaises(ValueError,self.host.read,other,lambda:self.key,self.supply)
        self.assertEqual(self.reads,1)
        self.assertTrue(self.get()[1])

    def test_half_pairs_never_cached(self):
        f,w = self.frames
        for pair in ((w,f),(w,w),(f,w[:-1]),(bytearray(f),w),[f,w],(f,b'!'+w[1:])):
            self.assertRaises(ValueError,self.host.read,self.c,lambda:self.key,lambda:(self.key,pair))
        self.assertFalse(self.get()[1])

    def test_clock_changed_on_miss_and_hit(self):
        for hit in (False,True):
            live = iter([self.key,replace(self.key,tick=281)])
            self.assertRaises(ValueError,self.host.read,self.c,lambda:next(live),self.supply)
            self.assertEqual(self.get()[1],hit)

    def test_reentrant(self):
        self.assertRaises(ValueError,self.host.read,self.c,lambda:self.key,self.get)
        self.assertRaises(ValueError,self.host.read,self.c,lambda:self.key,lambda:self.host.retire(self.key.session))
        self.assertFalse(self.get()[1])

    def test_bound_and_retire(self):
        self.get()
        for tick in (281,282):
            x = replace(self.key,tick=tick)
            self.host.read(replace(self.c,origin=x),lambda:x,lambda:(x,self.frames))
        self.assertFalse(self.get()[1])
        self.assertEqual(self.host.retire(self.key.session),2)
        self.assertFalse(self.get()[1])

    def test_malformed(self):
        for key,val in [('role','oracle'),('session','0'*64),('tick',True),('state',123)]:
            self.assertRaises(ValueError,replace,self.key,**{key:val})
        self.assertRaises(ValueError,ReturnCamera,False)
        self.assertRaises(ValueError,replace,self.c,ordered_rgb=self.c.ordered_rgb[:1])

    def test_drop_in_simulator(self):
        sim = Fixture()
        grant = sim.grant('ar-bp',2,h.pin('fixture only'))
        def live():
            s = sim.stamp()
            return Boundary(s['session'],h.pin('artificial prefix'),s['tick'],s['state'],s['chain'],s['owner'],
                            h.pin('approved RGB profile'))
        expected = Commitment(live(),tuple(grant['images']))
        original = sim.capture
        history = []
        def camera():
            pair,hit = self.host.read(expected,live,lambda:(live(),original()))
            history.append(hit)
            return pair
        sim.capture = camera
        self.assertEqual(camera(),sim.images)
        with TemporaryDirectory() as d:
            def reply(line):
                key = h.question(h.prompt(h.instruction(grant['objects'],grant['goal']),2),grant['images'])
                return h.wire.encode(dict(question=key,answer='A'))+b'\n'
            v = h.handback(d,grant,sim,reply)
        self.assertTrue(v['outcome']['witnessed'])
        self.assertEqual((history,sim.tick,len(v['returns'])),([False,True],840,2))
        self.assertRaises(ValueError,camera)


if __name__=='__main__':
    unittest.main()
